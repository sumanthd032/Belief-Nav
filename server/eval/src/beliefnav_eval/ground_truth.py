"""Pseudo ground truth for held-out queries (S9.2, docs/10 P3.2, docs/09
§3.1).

A joint reconstruction of the mapping walk (S1) and the held-out walks (S2)
is made with the same pipeline as the map, but the map itself never sees
S2. The joint model is carried into the map frame M by a similarity fitted
on the S1 cameras both models share. Each S2 keyframe's pose in M is its
truth; its uncertainty combines the pose covariance from its own
observations in the joint model with the residual of that fit.

Run from ``server/``:
    uv run --group gpu python -m beliefnav_eval.ground_truth \\
        --run RUN_DIR --map MAP_VERSION_DIR --held-out SESSION_ID... --out DIR
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path

import numpy as np

from beliefnav_api.localize.geometry import pose_covariance


def umeyama(src: np.ndarray, dst: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Similarity ``dst ~ s R src + t`` (least squares), as (s, R, t)."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    a, b = src - mu_s, dst - mu_d
    u, d, vt = np.linalg.svd(b.T @ a / len(src))
    e = np.eye(3)
    if np.linalg.det(u @ vt) < 0:
        e[2, 2] = -1
    r = u @ e @ vt
    s = float(np.trace(np.diag(d) @ e) / (a**2).sum(axis=1).mean())
    return s, r, mu_d - s * r @ mu_s


def robust_umeyama(
    src: np.ndarray, dst: np.ndarray, rounds: int = 3, k: float = 3.0
) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    """Umeyama refitted without points beyond ``k`` times the median residual;
    returns (s, R, t, residuals of all points)."""
    keep = np.ones(len(src), dtype=bool)
    for _ in range(rounds):
        s, r, t = umeyama(src[keep], dst[keep])
        res = np.linalg.norm((s * (r @ src.T)).T + t - dst, axis=1)
        keep = res <= max(k * float(np.median(res[keep])), 1e-6)
    return s, r, t, res


def build(run: Path, map_dir: Path, held_out: list[str], out: Path) -> dict:
    import pycolmap

    from beliefnav_map import features, keyframes

    st = run / "stages"
    kfs = keyframes.read(st / "keyframes" / "keyframes.jsonl")
    _, names = features.image_names(kfs)
    by_name = dict(zip(names, kfs, strict=True))
    rec = pycolmap.Reconstruction(str(st / "reconstruct" / "model"))
    rows = [
        json.loads(line)
        for line in (map_dir / "keyframes.jsonl").read_text().splitlines()
        if line.strip()
    ]
    in_map = {(r["session"], r["t_ns"]): r for r in rows}

    src, dst, s2 = [], [], []
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        k = by_name[img.name]
        c = np.asarray(img.projection_center())
        key = (k.session, k.t_ns)
        if k.session in held_out:
            s2.append((img, k))
        elif key in in_map:
            src.append(c)
            dst.append(np.asarray(in_map[key]["T_M_cam_cv"]).reshape(4, 4)[:3, 3])
    if len(src) < 10:
        raise ValueError(f"only {len(src)} cameras shared with the map")
    src_a, dst_a = np.array(src), np.array(dst)
    s, r, t, res = robust_umeyama(src_a, dst_a)
    sigma_align = float(np.sqrt(np.median(res**2)))
    tilt = math.degrees(math.acos(np.clip(r[1, 1], -1, 1)))

    pts = {pid: (s * (r @ p.xyz) + t) for pid, p in rec.points3D.items()}
    out.mkdir(parents=True, exist_ok=True)
    gt = []
    for img, k in sorted(s2, key=lambda x: (x[1].session, x[1].t_ns)):
        cfw = img.cam_from_world()
        r_m_c = r @ cfw.rotation.matrix().T
        c_m = s * (r @ np.asarray(img.projection_center())) + t
        t_m_c = np.eye(4)
        t_m_c[:3, :3] = r_m_c
        t_m_c[:3, 3] = c_m
        obs = [p for p in img.points2D if p.has_point3D()]
        if len(obs) < 20:
            continue
        p3 = np.array([pts[p.point3D_id] for p in obs])
        p2 = np.array([p.xy for p in obs])
        cov, sigma_px = pose_covariance(t_m_c, p3, p2, (k.fx, k.fy, k.cx, k.cy))
        sig_img = math.sqrt(max(float(np.trace(cov[:3, :3])) / 3.0, 0.0))
        gt.append(
            {
                "id": k.id,
                "session": k.session,
                "t_ns": k.t_ns,
                "floor": k.floor,
                "image": k.image,
                "intrinsics": [k.fx, k.fy, k.cx, k.cy, k.w, k.h],
                "T_A_Cgl": list(np.asarray(k.T_A_Cgl).reshape(16)),
                "T_M_Ccv": t_m_c.reshape(16).tolist(),
                "observations": len(obs),
                "sigma_px": sigma_px,
                "sigma_image_m": sig_img,
                "sigma_rot_deg": math.degrees(
                    math.sqrt(max(float(np.trace(cov[3:, 3:])) / 3.0, 0.0))
                ),
                "sigma_m": math.sqrt(sig_img**2 + sigma_align**2),
            }
        )
    (out / "gt.jsonl").write_text("".join(json.dumps(g) + "\n" for g in gt))
    sig = np.array([g["sigma_m"] for g in gt])
    summary = {
        "run": str(run),
        "map": str(map_dir),
        "held_out": held_out,
        "shared_cameras": len(src),
        "similarity": {
            "scale": s,
            "tilt_deg": tilt,
            "rotation": r.tolist(),
            "shift": t.tolist(),
        },
        "align_residual_m": {
            "median": float(np.median(res)),
            "p90": float(np.percentile(res, 90)),
            "rms_core": sigma_align,
        },
        "queries": len(gt),
        "sigma_m": {
            "median": float(np.median(sig)) if len(sig) else None,
            "p90": float(np.percentile(sig, 90)) if len(sig) else None,
        },
        "sigma_rot_deg_median": float(np.median([g["sigma_rot_deg"] for g in gt]))
        if gt
        else None,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def refine_on_map(
    gt_dir: Path,
    map_dir: Path,
    out: Path,
    near_m: float = 8.0,
    max_angle_deg: float = 60.0,
    keyframes: int = 8,
    min_inliers: int = 80,
    max_shift_m: float = 3.0,
    max_turn_deg: float = 10.0,
) -> dict:
    """Reference-map truth: each held-out frame registered on the map's own
    points at full resolution, using the joint-model pose only to choose the
    nearby keyframes (no retrieval) and as a sanity bound. A frame whose
    registration has fewer than ``min_inliers`` inliers, or lands farther
    than ``max_shift_m`` or ``max_turn_deg`` from the prior, has no truth.
    The joint model bends differently from the map by up to about a metre,
    so its poses alone do not fit the map's points (E-09-01)."""
    import pycolmap
    from PIL import Image

    from beliefnav_api.localize.index import MapIndex
    from beliefnav_api.localize.models import GpuModels
    from beliefnav_core import frames as fr
    from beliefnav_map.features import upright_turns

    rows = [
        json.loads(line)
        for line in (gt_dir / "gt.jsonl").read_text().splitlines()
        if line.strip()
    ]
    ix = MapIndex.load(map_dir)
    models = GpuModels()
    models.warm_up()
    kf_rot = []
    for line in (map_dir / "keyframes.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            kf_rot.append((r["image"], np.asarray(r["T_M_cam_cv"]).reshape(4, 4)))
    rot_of = dict(kf_rot)
    out.mkdir(parents=True, exist_ok=True)
    kept, shifts, turns_, dropped = (
        [],
        [],
        [],
        {"few_inliers": 0, "far_from_prior": 0, "no_keyframes": 0},
    )
    for r in rows:
        prior = np.asarray(r["T_M_Ccv"]).reshape(4, 4)
        d = np.linalg.norm(ix.centers - prior[:3, 3], axis=1)
        cand = [
            j
            for j in np.argsort(d)
            if d[j] <= near_m
            and math.degrees(
                math.acos(np.clip(rot_of[ix.names[j]][:3, 2] @ prior[:3, 2], -1, 1))
            )
            <= max_angle_deg
        ][:keyframes]
        if not cand:
            dropped["no_keyframes"] += 1
            continue
        with Image.open(r["image"]) as im:
            rgb = np.asarray(im.convert("RGB"))
        k = upright_turns(np.asarray(r["T_A_Cgl"]).reshape(4, 4))
        q = models.local(rgb, k)
        p2, p3, seen = [], [], set()
        for j, mm in zip(
            cand, models.match(q, [ix.local(int(j)) for j in cand]), strict=True
        ):
            pid = ix.point_ids[j]
            for qi, ki in mm:
                if int(qi) in seen or pid[ki] < 0:
                    continue
                seen.add(int(qi))
                p2.append(q["keypoints"][qi])
                p3.append(ix.xyz[int(pid[ki])])
        fx, fy, cx, cy, w, h = r["intrinsics"]
        cam = pycolmap.Camera(
            model="PINHOLE", width=int(w), height=int(h), params=[fx, fy, cx, cy]
        )
        est = pycolmap.AbsolutePoseEstimationOptions()
        est.ransac.max_error = 4.0 * w / 640.0
        ret = (
            pycolmap.estimate_and_refine_absolute_pose(
                np.asarray(p2, float).reshape(-1, 2),
                np.asarray(p3, float).reshape(-1, 3),
                cam,
                est,
            )
            if len(p2) >= min_inliers
            else None
        )
        if ret is None or int(ret["num_inliers"]) < min_inliers:
            dropped["few_inliers"] += 1
            continue
        t_m = fr.se3_inverse(np.vstack([ret["cam_from_world"].matrix(), [0, 0, 0, 1]]))
        shift = float(np.linalg.norm(t_m[:3, 3] - prior[:3, 3]))
        rel = t_m[:3, :3].T @ prior[:3, :3]
        turn = math.degrees(math.acos(np.clip((np.trace(rel) - 1) / 2, -1, 1)))
        if shift > max_shift_m or turn > max_turn_deg:
            dropped["far_from_prior"] += 1
            continue
        mask = np.asarray(ret["inlier_mask"], bool)
        p2a, p3a = np.asarray(p2, float)[mask], np.asarray(p3, float)[mask]
        cov, sigma_px = pose_covariance(t_m, p3a, p2a, (fx, fy, cx, cy))
        sig = math.sqrt(max(float(np.trace(cov[:3, :3])) / 3.0, 0.0))
        kept.append(
            {
                **r,
                "T_M_Ccv": t_m.reshape(16).tolist(),
                "prior_shift_m": shift,
                "prior_turn_deg": turn,
                "inliers": int(mask.sum()),
                "sigma_px": sigma_px,
                "sigma_m": sig,
                "sigma_rot_deg": math.degrees(
                    math.sqrt(max(float(np.trace(cov[3:, 3:])) / 3.0, 0.0))
                ),
            }
        )
        shifts.append(shift)
        turns_.append(turn)
    noise = consistency_noise(kept)
    for g in kept:
        g["sigma_pnp_m"] = g["sigma_m"]
        g["sigma_m"] = math.sqrt(g["sigma_m"] ** 2 + noise["position_m"] ** 2)
        g["sigma_rot_deg"] = math.sqrt(
            g["sigma_rot_deg"] ** 2 + noise["rotation_deg"] ** 2
        )
    (out / "gt.jsonl").write_text("".join(json.dumps(g) + "\n" for g in kept))
    sig = np.array([g["sigma_m"] for g in kept])
    summary = {
        "method": "reference-map registration at full resolution, joint-model prior",
        "noise_from_arcore": noise,
        "source": str(gt_dir),
        "map": str(map_dir),
        "frames": len(rows),
        "kept": len(kept),
        "dropped": dropped,
        "prior_shift_m": {
            "median": float(np.median(shifts)),
            "p90": float(np.percentile(shifts, 90)),
        }
        if shifts
        else None,
        "prior_turn_deg_median": float(np.median(turns_)) if turns_ else None,
        "sigma_m": {
            "median": float(np.median(sig)),
            "p90": float(np.percentile(sig, 90)),
        }
        if len(sig)
        else None,
        "sigma_rot_deg_median": float(np.median([g["sigma_rot_deg"] for g in kept]))
        if kept
        else None,
        "inliers_median": float(np.median([g["inliers"] for g in kept]))
        if kept
        else None,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def consistency_noise(rows: list[dict], max_dt_s: float = 1.0) -> dict:
    """Per-frame noise of a truth, from the relative pose of neighbouring
    frames (under ``max_dt_s`` apart, where ARCore drift is negligible)
    against ARCore's own relative motion: the median disagreement over the
    square root of two."""
    from beliefnav_core import frames as fr

    rows = sorted(rows, key=lambda r: (r["session"], r["t_ns"]))
    pos, rot = [], []
    for p, q in itertools.pairwise(rows):
        if p["session"] != q["session"] or q["t_ns"] - p["t_ns"] > max_dt_s * 1e9:
            continue
        a_p = fr.cv_from_gl(np.asarray(p["T_A_Cgl"]).reshape(4, 4))
        a_q = fr.cv_from_gl(np.asarray(q["T_A_Cgl"]).reshape(4, 4))
        m_p = np.asarray(p["T_M_Ccv"]).reshape(4, 4)
        m_q = np.asarray(q["T_M_Ccv"]).reshape(4, 4)
        diff = np.linalg.inv(np.linalg.inv(a_p) @ a_q) @ (np.linalg.inv(m_p) @ m_q)
        pos.append(float(np.linalg.norm(diff[:3, 3])))
        rot.append(
            math.degrees(math.acos(np.clip((np.trace(diff[:3, :3]) - 1) / 2, -1, 1)))
        )
    if not pos:
        return {"pairs": 0, "position_m": 0.0, "rotation_deg": 0.0}
    return {
        "pairs": len(pos),
        "position_m": float(np.median(pos)) / math.sqrt(2),
        "rotation_deg": float(np.median(rot)) / math.sqrt(2),
        "pair_disagreement_p90_m": float(np.percentile(pos, 90)),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--refine",
        type=Path,
        default=None,
        help="a joint-model truth to register on the map",
    )
    ap.add_argument("--run", type=Path)
    ap.add_argument("--map", type=Path, required=True)
    ap.add_argument("--held-out", nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.refine is not None:
        print(json.dumps(refine_on_map(a.refine, a.map, a.out), indent=1))
    else:
        print(json.dumps(build(a.run, a.map, a.held_out, a.out), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
