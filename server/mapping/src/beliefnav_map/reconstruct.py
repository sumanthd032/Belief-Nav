"""Reconstruction and alignment to ARCore (S7.4, P2.3; docs/08 §4.4, §4.5).

1. Database: one camera per session folder with the recorded intrinsics
   (PINHOLE, held fixed), or, for a plain video, a RADIAL camera from a focal
   guess that the bundle adjustment refines. ALIKED keypoints and the
   LightGlue matches of the gated pairs are imported and verified.
2. Mapping: COLMAP's incremental mapper (or GLOMAP), allowed to return
   several models. Separate models are kept apart; they are joined only
   through staircase bridges, later.
3. Alignment (per model): a robust Sim(3) from the SfM camera centres to
   each session's ARCore centres (RANSAC and Umeyama). The model is moved
   into the ARCore frame of its largest session, which makes it metric and
   gravity-aligned (+y up, so gravity is -y). If the walk is nearly straight,
   the rotation comes from the camera orientations instead (the roll about a
   line is not fixed by points on it).
4. Prior bundle adjustment: every session's ARCore centres, carried into the
   model frame by that session's alignment, become position priors with
   sigma = 0.05 m + 1.5% of the path walked since the session start. This
   removes the scale drift of a long corridor.

Sessions recorded together share one ARCore frame; different sessions do
not, which is why the priors are used only after each session is aligned
(D-0098). Alignment and priors work per ARCore frame (``Keyframe.frame``: a
session, split at its tracking losses).

The "arcore" mapper (D-0107) triangulates from the ARCore poses instead of
searching for them. With several frames (floors, stair bridges, segments)
``join`` first finds each frame's turn and shift into the largest one from
3D-3D matches (S7.4b). Models without poses (a plain video) are left in their own frame,
without metric scale or gravity.
"""

from __future__ import annotations

import json
import math
import multiprocessing
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import ReconstructionConfig
from beliefnav_map import join
from beliefnav_map.keyframes import Keyframe
from beliefnav_map.matching import path_positions

UP = np.array([0.0, 1.0, 0.0])


# Geometry (numpy only, so it is tested without COLMAP).


def umeyama(src: np.ndarray, tgt: np.ndarray) -> np.ndarray:
    """4x4 similarity ``tgt <- src`` (scale times rotation, translation)
    minimising the squared distances (Umeyama 1991)."""
    mu_s, mu_t = src.mean(0), tgt.mean(0)
    a, b = src - mu_s, tgt - mu_t
    u, d, vt = np.linalg.svd(b.T @ a / len(src))
    e = np.eye(3)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        e[2, 2] = -1.0
    r = u @ e @ vt
    var = (a**2).sum() / len(src)
    s = float(np.trace(np.diag(d) @ e) / var) if var > 0 else 1.0
    return sim3(s, r, mu_t - s * r @ mu_s)


def sim3(s: float, r: np.ndarray, t: np.ndarray) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = s * np.asarray(r)
    m[:3, 3] = t
    return m


def sim3_parts(m: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    s = float(np.cbrt(np.linalg.det(m[:3, :3])))
    return s, m[:3, :3] / s, m[:3, 3]


def apply(m: np.ndarray, p: np.ndarray) -> np.ndarray:
    return p @ m[:3, :3].T + m[:3, 3]


def spread_ratio(p: np.ndarray) -> float:
    """Second over first singular value of the centred points: near zero for
    points on a line."""
    if len(p) < 3:
        return 0.0
    sv = np.linalg.svd(p - p.mean(0), compute_uv=False)
    return float(sv[1] / sv[0]) if sv[0] > 0 else 0.0


def mean_rotation(rs: np.ndarray) -> np.ndarray:
    """Chordal L2 mean of rotation matrices (projection of their sum)."""
    u, _, vt = np.linalg.svd(rs.sum(0))
    e = np.eye(3)
    e[2, 2] = np.sign(np.linalg.det(u @ vt))
    return u @ e @ vt


def fit_scale_translation(
    src: np.ndarray, tgt: np.ndarray, r: np.ndarray
) -> tuple[float, np.ndarray]:
    rs = src @ r.T
    a, b = rs - rs.mean(0), tgt - tgt.mean(0)
    s = float((a * b).sum() / max((a**2).sum(), 1e-12))
    return s, tgt.mean(0) - s * rs.mean(0)


@dataclass
class Alignment:
    T: np.ndarray  # 4x4 similarity, ARCore A_s <- model
    inliers: np.ndarray
    rmse_m: float
    from_orientations: bool


def align(
    model_centres: np.ndarray,
    model_r_world_from_cam: np.ndarray,
    arcore_centres: np.ndarray,
    arcore_r_world_from_cam: np.ndarray,
    cfg: ReconstructionConfig,
) -> Alignment | None:
    """Robust Sim(3) ``A_s <- model`` for one session (both rotation stacks
    use the same camera convention)."""
    n = len(model_centres)
    if n < max(3, cfg.align_min_images):
        return None
    from_orient = spread_ratio(arcore_centres) < cfg.align_min_spread_ratio
    if from_orient:
        r = mean_rotation(
            arcore_r_world_from_cam @ model_r_world_from_cam.transpose(0, 2, 1)
        )

        def fit(idx: np.ndarray) -> np.ndarray:
            sc, t = fit_scale_translation(model_centres[idx], arcore_centres[idx], r)
            return sim3(sc, r, t)

        size = 2
    else:

        def fit(idx: np.ndarray) -> np.ndarray:
            return umeyama(model_centres[idx], arcore_centres[idx])

        size = 3
    rng = np.random.default_rng(cfg.align_seed)
    best, inl = None, np.zeros(n, dtype=bool)
    for _ in range(cfg.align_ransac_iterations):
        pick = rng.choice(n, size, replace=False)
        if size == 3 and spread_ratio(model_centres[pick]) < 1e-3:
            continue
        m = fit(pick)
        res = np.linalg.norm(apply(m, model_centres) - arcore_centres, axis=1)
        cand = res < cfg.align_max_error_m
        if cand.sum() > inl.sum():
            best, inl = m, cand
    if best is None or inl.sum() < 3:
        return None
    best = fit(inl)
    res = np.linalg.norm(apply(best, model_centres) - arcore_centres, axis=1)
    inl = res < cfg.align_max_error_m
    if inl.mean() < cfg.align_min_inlier_ratio:
        return None
    res = np.linalg.norm(apply(best, model_centres) - arcore_centres, axis=1)
    return Alignment(best, inl, float(np.sqrt((res[inl] ** 2).mean())), from_orient)


def prior_sigma(path_m: np.ndarray, cfg: ReconstructionConfig) -> np.ndarray:
    return cfg.prior_sigma_m + cfg.prior_sigma_per_m * np.asarray(path_m)


def gravity_err_deg(r_cam_from_m: np.ndarray, r_cam_from_a: np.ndarray) -> float:
    """Angle between world up seen from the camera in the map and in ARCore."""
    a, b = r_cam_from_m @ UP, r_cam_from_a @ UP
    return math.degrees(math.acos(max(-1.0, min(1.0, float(a @ b)))))


# COLMAP.


def build_database(
    kfs: list[Keyframe],
    root: Path,
    names: list[str],
    local_h5: Path,
    matches_h5: Path,
    pairs_txt: Path,
    out: Path,
) -> tuple[Path, dict[str, int]]:
    import pycolmap
    from hloc.reconstruction import (
        create_empty_db,
        estimation_and_geometric_verification,
        get_image_ids,
        import_features,
        import_matches,
    )

    db_path = out / "database.db"
    create_empty_db(db_path)
    known = all(k.intrinsics_known for k in kfs)
    model = "PINHOLE" if known else "RADIAL"
    pycolmap.import_images(
        db_path,
        root,
        pycolmap.CameraMode.PER_FOLDER,
        image_names=names,
        options=pycolmap.ImageReaderOptions(camera_model=model),
    )
    image_ids = get_image_ids(db_path)
    by_name = dict(zip(names, kfs, strict=True))
    with pycolmap.Database.open(db_path) as db:
        done = set()
        for img in db.read_all_images():
            if img.camera_id in done:
                continue
            k = by_name[img.name]
            cam = db.read_camera(img.camera_id)
            if k.intrinsics_known:
                cam.params = [k.fx, k.fy, k.cx, k.cy]
            else:
                cam.params = [k.fx, k.cx, k.cy, 0.0, 0.0]
            cam.has_prior_focal_length = k.intrinsics_known
            db.update_camera(cam)
            done.add(img.camera_id)
        import_features(image_ids, db, local_h5)
        import_matches(image_ids, db, pairs_txt, matches_h5)
    estimation_and_geometric_verification(db_path, pairs_txt)
    return db_path, image_ids


def arcore_reference(
    db_path: Path,
    kfs: list[Keyframe],
    names: list[str],
    to_root: dict[str, np.ndarray] | None = None,
):
    """A model holding the database's cameras and rigs and the frames and
    images of ``kfs``, each posed by ARCore. Without ``to_root`` all
    keyframes must share one ARCore frame; with it, each frame's poses are
    carried into the root frame by ``to_root[frame]`` (S7.4b)."""
    import pycolmap

    frames = {k.frame for k in kfs}
    if any(k.T_A_Cgl is None for k in kfs) or (to_root is None and len(frames) != 1):
        raise ValueError(f"the arcore mapper needs one posed session, got {frames}")
    by_name = dict(zip(names, kfs, strict=True))
    rec = pycolmap.Reconstruction()
    with pycolmap.Database.open(db_path) as db:
        for c in db.read_all_cameras():
            rec.add_camera(c)
        for r in db.read_all_rigs():
            rec.add_rig(r)
        images = {
            img.frame_id: img for img in db.read_all_images() if img.name in by_name
        }
        for f in db.read_all_frames():
            if f.frame_id not in images:
                continue
            k = by_name[images[f.frame_id].name]
            w = fr.cv_from_gl(np.asarray(k.T_A_Cgl).reshape(4, 4))
            if to_root is not None:
                w = to_root[k.frame] @ w
            cw = fr.se3_inverse(w)
            f.rig_from_world = pycolmap.Rigid3d(
                pycolmap.Rotation3d(cw[:3, :3]), cw[:3, 3]
            )
            rec.add_frame(f)
        for img in images.values():
            rec.add_image(img)
    return rec


def triangulate(rec, db_path: Path, root: Path, out: Path):
    import pycolmap

    out.mkdir(parents=True, exist_ok=True)
    return pycolmap.triangulate_points(rec, db_path, root, out, clear_points=True)


def run_mapper(
    db_path: Path,
    root: Path,
    out: Path,
    known: bool,
    cfg: ReconstructionConfig,
    kfs: list[Keyframe],
    names: list[str],
    wifi: dict | None = None,
    bridges: frozenset[str] = frozenset(),
):
    import pycolmap

    models = out / "models"
    models.mkdir(parents=True, exist_ok=True)
    threads = min(multiprocessing.cpu_count(), 16)
    if cfg.mapper == "arcore":
        if len({k.frame for k in kfs}) == 1:
            ref = arcore_reference(db_path, kfs, names)
            return {0: triangulate(ref, db_path, root, models / "0")}
        j = join.join(kfs, names, db_path, root, out / "join", cfg, wifi, bridges)
        (out / "join.json").write_text(
            json.dumps(
                {k: v for k, v in j.items() if k != "transforms"}
                | {"transforms": {f: t.tolist() for f, t in j["transforms"].items()}},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        keep = [i for i, k in enumerate(kfs) if k.frame in j["transforms"]]
        ref = arcore_reference(
            db_path,
            [kfs[i] for i in keep],
            [names[i] for i in keep],
            j["transforms"],
        )
        return {0: triangulate(ref, db_path, root, models / "0")}
    if cfg.mapper == "global":
        opts = pycolmap.GlobalPipelineOptions(
            min_num_matches=cfg.min_num_matches,
            min_model_size=cfg.min_model_size,
            multiple_models=True,
            num_threads=threads,
        )
        return pycolmap.global_mapping(db_path, root, models, opts)
    refine = cfg.refine_intrinsics_known or not known
    opts = pycolmap.IncrementalPipelineOptions(
        min_num_matches=cfg.min_num_matches,
        min_model_size=cfg.min_model_size,
        multiple_models=True,
        num_threads=threads,
        ba_refine_focal_length=refine,
        ba_refine_principal_point=False,
        ba_refine_extra_params=refine,
    )
    return pycolmap.incremental_mapping(db_path, root, models, opts)


def _session_arrays(rec, by_name: dict[str, Keyframe]):
    """Per session: image ids, model centres and rotations (world from
    camera, OpenCV), and the ARCore ones of the same images."""
    out: dict[str, dict] = {}
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        k = by_name[img.name]
        if k.T_A_Cgl is None:
            continue
        cfw = img.cam_from_world()
        a = fr.cv_from_gl(np.asarray(k.T_A_Cgl).reshape(4, 4))
        d = out.setdefault(k.frame, {"ids": [], "mc": [], "mr": [], "ac": [], "ar": []})
        d["ids"].append(iid)
        d["mc"].append(img.projection_center())
        d["mr"].append(cfw.rotation.matrix().T)
        d["ac"].append(a[:3, 3])
        d["ar"].append(a[:3, :3])
    return {s: {k: np.asarray(v) for k, v in d.items()} for s, d in out.items()}


def _to_sim3d(m: np.ndarray):
    import pycolmap

    s, r, t = sim3_parts(m)
    return pycolmap.Sim3d(s, pycolmap.Rotation3d(r), t)


def align_model(rec, by_name: dict[str, Keyframe], cfg: ReconstructionConfig) -> dict:
    """Move ``rec`` into the ARCore frame of its largest session. Returns the
    per-session alignments, each as ``A_s <- M`` after the move."""
    arrays = _session_arrays(rec, by_name)
    fits = {
        s: align(d["mc"], d["mr"], d["ac"], d["ar"], cfg) for s, d in arrays.items()
    }
    fits = {s: f for s, f in fits.items() if f is not None}
    if not fits:
        return {"aligned": False, "reason": "no session could be aligned"}
    ref = max(fits, key=lambda s: len(arrays[s]["ids"]))
    m_from_model = fits[ref].T
    rec.transform(_to_sim3d(m_from_model))
    model_from_m = np.linalg.inv(m_from_model)
    sessions = {}
    for s, f in fits.items():
        a_from_m = f.T @ model_from_m
        sc, r, _ = sim3_parts(a_from_m)
        sessions[s] = {
            "A_from_M": a_from_m.tolist(),
            "scale": sc,
            "tilt_deg": math.degrees(fr.tilt(r.T)),
            "rmse_m": f.rmse_m,
            "inlier_ratio": float(f.inliers.mean()),
            "images": len(f.inliers),
            "from_orientations": f.from_orientations,
        }
    return {"aligned": True, "reference": ref, "sessions": sessions}


def gravity_errors(rec, by_name: dict[str, Keyframe], alignment: dict) -> list[float]:
    """Per image of an aligned session: the map's +y against ARCore's up,
    both seen from the camera. Any tilt of the alignment or error of the SfM
    orientation shows here."""
    errs = []
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        k = by_name[img.name]
        if k.T_A_Cgl is None or k.frame not in alignment.get("sessions", {}):
            continue
        a = fr.cv_from_gl(np.asarray(k.T_A_Cgl).reshape(4, 4))
        errs.append(
            gravity_err_deg(img.cam_from_world().rotation.matrix(), a[:3, :3].T)
        )
    return errs


def floor_levels(
    rec, by_name: dict[str, Keyframe], bridges: frozenset[str]
) -> dict[int, float]:
    """Camera height per floor in the model frame: the most-keyframed floor's
    median, the others by the bridges' climbs (``join.floor_climbs``)."""
    ys: dict[int, list[float]] = {}
    for iid in rec.reg_image_ids():
        k = by_name[rec.image(iid).name]
        if k.session not in bridges and k.floor is not None:
            ys.setdefault(k.floor, []).append(
                float(rec.image(iid).projection_center()[1])
            )
    if not ys:
        return {}
    ref = max(ys, key=lambda f: len(ys[f]))
    climbs = join.floor_climbs(list(by_name.values()), bridges)
    levels = {ref: float(np.median(ys[ref]))}
    for f in sorted(ys):
        steps = range(min(ref, f) + 1, max(ref, f) + 1)
        if f != ref and all(s in climbs for s in steps):
            rise = sum(climbs[s] for s in steps)
            levels[f] = levels[ref] + (rise if f > ref else -rise)
    return levels


def prior_bundle_adjust(
    rec,
    kfs: list[Keyframe],
    by_name: dict[str, Keyframe],
    alignment: dict,
    known: bool,
    cfg: ReconstructionConfig,
    levels: dict[int, float] | None = None,
    bridges: frozenset[str] = frozenset(),
) -> int:
    """Position priors from ARCore; with ``levels`` (floor-plane prior), a
    floor keyframe's prior height is its floor's level, tightly."""
    import pycolmap

    path = dict(zip([k.image for k in kfs], path_positions(kfs), strict=True))
    priors = []
    ba = pycolmap.BundleAdjustmentConfig()
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        ba.add_image(iid)
        k = by_name[img.name]
        if k.T_A_Cgl is None or k.frame not in alignment["sessions"]:
            continue
        m_from_a = np.linalg.inv(np.asarray(alignment["sessions"][k.frame]["A_from_M"]))
        c = apply(m_from_a, np.asarray(k.T_A_Cgl).reshape(4, 4)[None, :3, 3])[0]
        # The prior is in the model frame, so sigma scales with the alignment.
        sigma = float(prior_sigma(path[k.image], cfg)) * sim3_parts(m_from_a)[0]
        cov = np.eye(3) * sigma**2
        if levels and k.session not in bridges and k.floor in levels:
            c[1] = levels[k.floor]
            cov[1, 1] = cfg.floor_plane_sigma_m**2
        priors.append(
            pycolmap.PosePrior(
                corr_data_id=img.data_id,
                position=c,
                position_covariance=cov,
                coordinate_system=pycolmap.PosePriorCoordinateSystem.CARTESIAN,
            )
        )
    if not priors:
        return 0
    if known and not cfg.refine_intrinsics_known:
        for cid in rec.cameras:
            ba.set_constant_cam_intrinsics(cid)
    opts = pycolmap.BundleAdjustmentOptions()
    opts.refine_focal_length = not known
    opts.refine_extra_params = not known
    opts.refine_principal_point = False
    adjuster = pycolmap.create_pose_prior_bundle_adjuster(
        opts, pycolmap.PosePriorBundleAdjustmentOptions(), ba, priors, rec
    )
    adjuster.solve()
    return len(priors)


def model_stats(rec, by_name: dict[str, Keyframe], total: dict[str, int]) -> dict:
    per: dict[str, int] = {}
    for iid in rec.reg_image_ids():
        s = by_name[rec.image(iid).name].session
        per[s] = per.get(s, 0) + 1
    errs = [p.error for p in rec.points3D.values()]
    return {
        "images": rec.num_reg_images(),
        "points": rec.num_points3D(),
        "registered": {
            s: {"images": n, "of": total[s], "rate": n / total[s]}
            for s, n in per.items()
        },
        "reprojection_px_mean": rec.compute_mean_reprojection_error(),
        "reprojection_px_median": float(np.median(errs)) if errs else None,
        "track_length_mean": rec.compute_mean_track_length(),
        "cameras": {
            int(cid): {"model": c.model_name, "params": [float(x) for x in c.params]}
            for cid, c in rec.cameras.items()
        },
    }


def reconstruct(
    kfs: list[Keyframe],
    root: Path,
    names: list[str],
    local_h5: Path,
    matches_h5: Path,
    pairs_txt: Path,
    cfg: ReconstructionConfig,
    out: Path,
    wifi: dict | None = None,
    bridges: frozenset[str] = frozenset(),
) -> dict:
    db_path, _ = build_database(kfs, root, names, local_h5, matches_h5, pairs_txt, out)
    known = all(k.intrinsics_known for k in kfs)
    models = run_mapper(db_path, root, out, known, cfg, kfs, names, wifi, bridges)
    if not models:
        raise RuntimeError("the mapper reconstructed no model")
    by_name = dict(zip(names, kfs, strict=True))
    total: dict[str, int] = {}
    for k in kfs:
        total[k.session] = total.get(k.session, 0) + 1
    order = sorted(models, key=lambda i: -models[i].num_reg_images())
    components = []
    for rank, idx in enumerate(order):
        rec = models[idx]
        alignment = align_model(rec, by_name, cfg)
        priors = 0
        if alignment["aligned"] and cfg.prior_bundle_adjustment:
            levels = (
                floor_levels(rec, by_name, bridges) if cfg.floor_plane_prior else None
            )
            priors = prior_bundle_adjust(
                rec, kfs, by_name, alignment, known, cfg, levels, bridges
            )
            rounds = cfg.retriangulation_rounds if cfg.mapper == "arcore" else 0
            for r in range(rounds):
                rec = triangulate(rec, db_path, root, out / "retriangulated" / str(r))
                priors = prior_bundle_adjust(
                    rec, kfs, by_name, alignment, known, cfg, levels, bridges
                )
            # The adjusted model moved a little; align again for the report.
            alignment = align_model(rec, by_name, cfg)
        grav = gravity_errors(rec, by_name, alignment) if alignment["aligned"] else []
        tilts = [
            v["tilt_deg"]
            for s, v in alignment.get("sessions", {}).items()
            if s != alignment.get("reference")
        ]
        comp = {
            "component": rank,
            **model_stats(rec, by_name, total),
            "alignment": alignment,
            "position_priors": priors,
            "gravity_err_deg_median": float(np.median(grav)) if grav else None,
            "alignment_tilt_deg_mean": float(np.mean(tilts)) if tilts else None,
        }
        comp["gravity_ok"] = (
            None
            if comp["gravity_err_deg_median"] is None
            else comp["gravity_err_deg_median"] < cfg.max_alignment_tilt_deg
            and (
                not tilts
                or comp["alignment_tilt_deg_mean"] < cfg.max_alignment_tilt_deg
            )
        )
        d = out / ("model" if rank == 0 else f"components/{rank}")
        d.mkdir(parents=True, exist_ok=True)
        rec.write(d)
        components.append(comp)
    (out / "reconstruction.json").write_text(
        json.dumps(components, indent=2, default=float) + "\n", encoding="utf-8"
    )
    return {"components": components, "keyframes": len(kfs)}
