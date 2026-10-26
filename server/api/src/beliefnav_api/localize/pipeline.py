"""One localization request (docs/06 §3.2 to §3.4)."""

from __future__ import annotations

import io
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from beliefnav_api.localize import geometry as geo
from beliefnav_api.localize.index import MapIndex
from beliefnav_api.localize.models import Models
from beliefnav_core import frames as fr
from beliefnav_core.calibration.calibrators import LogisticCalibrator
from beliefnav_core.config import LocalizationConfig
from beliefnav_core.schemas import api

FEATURES = (
    "log_inliers",
    "inlier_ratio",
    "retrieval_sim",
    "alias_margin",
    "reproj_px",
    "gravity_err_deg",
)


def phi(h: dict) -> list[float]:
    """The fix-correctness features of docs/07 §3.2, in ``FEATURES`` order."""
    return [
        math.log1p(h["inliers"]),
        h["inlier_ratio"],
        h["retrieval_sim"],
        h["alias_margin"],
        h["reproj_px"],
        h["gravity_err_deg"],
    ]


class PCorrect:
    """``p_correct`` from the features: the fitted calibrator of the map
    version (``calibrators/p_correct.json``, S9.5) or, until one is fitted,
    the prior of ``LocalizationConfig`` on the inlier count alone."""

    def __init__(self, cfg: LocalizationConfig, path: Path | None = None):
        self.cfg = cfg
        self.model: LogisticCalibrator | None = None
        self.version = "prior-v0"
        self.prior_correct: float | None = None
        if path is not None and path.exists():
            d = json.loads(path.read_text())
            self.model = LogisticCalibrator(
                tuple(d["mean"]), tuple(d["scale"]), tuple(d["coef"]), d["intercept"]
            )
            self.version = d.get("version", "fitted")
            self.prior_correct = d.get("prior_correct")

    def info(self) -> api.FixCalibrator | None:
        """What the phone needs to read ``p_correct`` (D-0158); None for the
        prior or a fit written before the base rate was recorded."""
        if self.model is None or self.prior_correct is None:
            return None
        return api.FixCalibrator(
            p_correct_version=self.version, prior_correct=self.prior_correct
        )

    def __call__(self, h: dict) -> float:
        if self.model is not None:
            return float(self.model.predict([phi(h)])[0])
        z = (h["inliers"] - self.cfg.prior_inliers_mid) / self.cfg.prior_inliers_width
        return float(1.0 / (1.0 + math.exp(-z)))


def calibrator_dir(map_version: str, root: Path | None = None) -> Path:
    """Where the fitted calibrators of a map version live (S9.5)."""
    from beliefnav_core.paths import data_root

    return (root or data_root()) / "localization" / map_version / "calibrators"


def cov_inflation(path: Path | None) -> float:
    """The fitted covariance inflation factor (1 until one is fitted)."""
    if path is None or not path.exists():
        return 1.0
    return float(json.loads(path.read_text())["factor"])


CARRIED = "carried_from.json"


class Calibration:
    """The calibrators of one map version: ``p_correct``, the covariance
    inflation, whether both files exist, and the version they were carried
    from when a Studio publish copied them (``carry_calibrators``)."""

    def __init__(self, map_version: str, cfg: LocalizationConfig, root=None):
        d = calibrator_dir(map_version, root)
        self.p_correct = PCorrect(cfg, d / "p_correct.json")
        self.inflation = cov_inflation(d / "cov_inflation.json")
        self.fitted = has_calibrators(map_version, root)
        carried = d / CARRIED
        self.carried_from = (
            json.loads(carried.read_text())["map_version"] if carried.exists() else None
        )


def has_calibrators(map_version: str, root: Path | None = None) -> bool:
    d = calibrator_dir(map_version, root)
    return (d / "p_correct.json").exists() and (d / "cov_inflation.json").exists()


def carry_calibrators(
    base: str, version: str, root: Path, note: dict | None = None
) -> bool:
    """Copy the calibrators of ``base`` to ``version``. Valid only when the
    new version keeps the base's keyframes and points (a Studio publish edits
    the map products, not the reconstruction). False when ``base`` has none."""
    import shutil

    src = calibrator_dir(base, root)
    if not src.is_dir():
        return False
    dst = calibrator_dir(version, root)
    dst.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        if f.is_file() and f.name != CARRIED:
            shutil.copy2(f, dst / f.name)
    origin = base
    if (src / CARRIED).exists():  # keep the version that was actually fitted
        origin = json.loads((src / CARRIED).read_text()).get("fitted_on", base)
    (dst / CARRIED).write_text(
        json.dumps({"map_version": base, "fitted_on": origin, **(note or {})}) + "\n"
    )
    return True


@dataclass
class LocalizeRun:
    """One request's response, its candidates before the p_correct cut, and
    the navigation node it is placed at: the best answer's place, else the
    place of the best retrieved keyframe (the change flags of S14.8)."""

    resp: api.LocalizeResponse
    debug: list[dict]
    area: str | None


class Localizer:
    def __init__(
        self,
        index: MapIndex,
        models: Models,
        cfg: LocalizationConfig | None = None,
        p_correct: PCorrect | None = None,
        inflation: float = 1.0,
        fallback=None,
    ):
        self.index = index
        self.models = models
        self.cfg = cfg or LocalizationConfig()
        self.p_correct = p_correct or PCorrect(self.cfg)
        self.inflation = inflation
        self.fallback = fallback

    def localize(
        self, jpeg: bytes, meta: api.LocalizeMeta
    ) -> tuple[api.LocalizeResponse, list[dict]]:
        """The response, and every candidate before the p_correct cut (for the
        harness and the calibrator)."""
        run = self.run(jpeg, meta)
        return run.resp, run.debug

    def run(self, jpeg: bytes, meta: api.LocalizeMeta) -> LocalizeRun:
        import pycolmap

        cfg, ix = self.cfg, self.index
        t0 = time.perf_counter()
        image = Image.open(io.BytesIO(jpeg)).convert("RGB")
        rgb = np.asarray(image)
        k = meta.intrinsics
        sx, sy = image.width / k.w, image.height / k.h
        intr = (k.fx * sx, k.fy * sy, k.cx * sx, k.cy * sy)
        turns = _upright_turns(meta.T_A_Cgl)

        q_desc = self.models.describe(image, turns)
        allowed = np.ones(len(ix.names), dtype=bool)
        if meta.prior is not None and meta.prior.floors:
            allowed = np.isin(ix.floors, meta.prior.floors)
        sims_all = ix.desc @ q_desc
        sims_all[~allowed] = -np.inf
        n = min(cfg.retrieval_top_k, int(allowed.sum()))
        top = np.argsort(-sims_all)[:n]
        sims = sims_all[top]
        clusters = geo.place_clusters(
            top, sims, ix.floors, ix.places, cfg.max_clusters, cfg.keyframes_per_cluster
        )
        t1 = time.perf_counter()

        q = self.models.local(rgb, turns)
        kf_ids = [j for c in clusters for j in c.keyframes]
        kf_feats = {j: ix.local(j) for j in kf_ids}
        matches = dict(
            zip(
                kf_ids, self.models.match(q, [kf_feats[j] for j in kf_ids]), strict=True
            )
        )
        t2 = time.perf_counter()

        cam = pycolmap.Camera(
            model="PINHOLE", width=image.width, height=image.height, params=list(intr)
        )
        est = pycolmap.AbsolutePoseEstimationOptions()
        est.ransac.max_error = cfg.reprojection_px_at_640 * image.width / 640.0
        est.ransac.max_num_trials = cfg.ransac_max_iterations
        top_floors = ix.floors[top]
        cands: list[geo.Candidate] = []
        for c in clusters:
            p2, p3, seen = [], [], set()
            for j in c.keyframes:
                pid = ix.point_ids[j]
                for qi, ki in matches[j]:
                    if qi in seen or ki >= len(pid) or pid[ki] < 0:
                        continue
                    seen.add(int(qi))
                    p2.append(q["keypoints"][qi])
                    p3.append(ix.xyz[int(pid[ki])])
            cand = self._solve(
                np.asarray(p2, float).reshape(-1, 2),
                np.asarray(p3, float).reshape(-1, 3),
                cam,
                est,
                intr,
                meta,
                c.floor,
                c.best_sim,
                sims,
                top_floors,
            )
            if cand is not None:
                cands.append(cand)
        good = [
            c
            for c in cands
            if c.extra["gravity_ok"] and c.inliers >= cfg.low_texture_inliers
        ]
        if self.fallback is not None and not good and len(top):
            for j in top[: cfg.low_texture_keyframes]:
                p2a, p3a = self.fallback.correspondences(image, int(j), self.index, cfg)
                cand = self._solve(
                    p2a,
                    p3a,
                    cam,
                    est,
                    intr,
                    meta,
                    int(ix.floors[j]),
                    float(sims_all[j]),
                    sims,
                    top_floors,
                )
                if cand is not None:
                    cand.extra["fallback"] = True
                    cands.append(cand)
        t3 = time.perf_counter()

        kept = geo.merge_duplicates(
            [c for c in cands if c.extra["gravity_ok"]],
            cfg.merge_distance_m,
            cfg.merge_angle_deg,
        )
        hyps = []
        for c in kept:
            p = self.p_correct(c.extra)
            c.extra["p_correct"] = p
            if p < cfg.min_p_correct:
                continue
            hyps.append(
                api.LocalizeHypothesis(
                    T_M_Ccv=fr.to_row_major(c.t_m_ccv),
                    cov6=[
                        float(v) for v in (self.inflation * c.extra["cov6"]).reshape(36)
                    ],
                    floor=c.floor,
                    place_node=c.extra["place"],
                    inliers=c.inliers,
                    inlier_ratio=c.extra["inlier_ratio"],
                    retrieval_sim=c.extra["retrieval_sim"],
                    alias_margin=c.extra["alias_margin"],
                    reproj_px=c.extra["reproj_px"],
                    p_correct=min(max(p, 0.0), 1.0),
                )
            )
        hyps.sort(key=lambda h: -h.p_correct)
        hyps = hyps[: cfg.max_hypotheses]
        reason = None
        if not hyps:
            reason = (
                api.EmptyReason.LOW_TEXTURE
                if len(q["keypoints"]) < cfg.low_texture_keypoints
                else api.EmptyReason.NO_OVERLAP
            )
        ms = lambda a, b: (b - a) * 1000.0  # noqa: E731
        resp = api.LocalizeResponse(
            request_id=meta.request_id,
            map_version=ix.map_version,
            latency_ms=api.LocalizeLatency(
                retrieval=ms(t0, t1),
                matching=ms(t1, t2),
                pnp=ms(t2, t3),
                total=ms(t0, time.perf_counter()),
            ),
            calibrator=self.p_correct.info(),
            hypotheses=hyps,
            reason=reason,
        )
        debug = [
            {
                "T_M_Ccv": c.t_m_ccv.tolist(),
                "floor": c.floor,
                **{k: v for k, v in c.extra.items() if k not in ("cov6",)},
                "cov6": c.extra["cov6"].tolist(),
            }
            for c in cands
        ]
        if hyps:
            area = hyps[0].place_node
        else:
            area = ix.places[int(top[0])] if len(top) else None
        return LocalizeRun(resp, debug, area)

    def _solve(
        self, p2a, p3a, cam, est, intr, meta, cluster_floor, best_sim, sims, top_floors
    ) -> geo.Candidate | None:
        """Gravity-checked PnP on 2D-3D correspondences, with the covariance
        and the fix features of one candidate."""
        import pycolmap

        cfg, ix = self.cfg, self.index
        if len(p2a) < cfg.min_inliers:
            return None
        ret = pycolmap.estimate_and_refine_absolute_pose(p2a, p3a, cam, est)
        if ret is None or int(ret["num_inliers"]) < cfg.min_inliers:
            return None
        cfw = ret["cam_from_world"].matrix()
        t_m_ccv = fr.se3_inverse(np.vstack([cfw, [0, 0, 0, 1]]))
        g_err = geo.gravity_error_deg(t_m_ccv[:3, :3], meta.gravity_Cgl)
        mask = np.asarray(ret["inlier_mask"], bool)
        cov, sigma = geo.pose_covariance(t_m_ccv, p3a[mask], p2a[mask], intr)
        proj = _reproj(t_m_ccv, p3a[mask], p2a[mask], intr)
        floor = ix.floor_of(float(t_m_ccv[1, 3]), cluster_floor)
        h = {
            "inliers": int(mask.sum()),
            "inlier_ratio": float(mask.mean()),
            "retrieval_sim": best_sim,
            "alias_margin": geo.alias_margin(sims, top_floors, floor),
            "reproj_px": float(np.median(proj)),
            "gravity_err_deg": g_err,
            "cluster_floor": cluster_floor,
            "gravity_ok": g_err <= cfg.gravity_gate_deg,
        }
        return geo.Candidate(
            t_m_ccv,
            floor,
            h["inliers"],
            {
                **h,
                "cov6": cov,
                "sigma_px": sigma,
                "place": ix.nearest_node(floor, t_m_ccv[:3, 3]),
            },
        )


def _upright_turns(t_a_cgl) -> int:
    from beliefnav_map.features import upright_turns

    return upright_turns(np.asarray(t_a_cgl, float).reshape(4, 4))


def _reproj(t_m_ccv, pts3d, pts2d, intr) -> np.ndarray:
    uv = geo._project(t_m_ccv[:3, 3], t_m_ccv[:3, :3], pts3d, np.asarray(intr))
    return np.linalg.norm(uv - pts2d, axis=1)
