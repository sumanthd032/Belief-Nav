"""Local matching and the VIO-consistency gate (S7.4; docs/08 §4.4).

1. LightGlue matches the ALIKED features of every selected pair (hloc's
   ``aliked+lightglue``) into ``matches.h5``.
2. Same-session loop closures (prior and retrieval pairs) are checked against
   ARCore: the relative pose estimated from the matches must agree with the
   ARCore relative pose within ``vio_gate_sigmas`` sigma in rotation and, when
   the ARCore baseline is long enough to give a direction, in the direction
   of travel. Sigma grows with the path walked between the two frames, since
   ARCore drifts with distance. Sequential pairs are not gated (they are the
   trajectory itself), and cross-session pairs cannot be (their ARCore
   frames are unrelated).

The surviving pairs go to ``pairs_gated.txt``; every judged pair and its
errors go to ``vio_gate.jsonl``.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import MatchConfig
from beliefnav_map.keyframes import Keyframe
from beliefnav_map.pairs import SEQUENTIAL


@dataclass
class GateResult:
    ok: bool
    rotation_err_deg: float
    direction_err_deg: float | None
    baseline_m: float
    path_m: float


def arcore_cam2_from_cam1(t_a_cgl_1: np.ndarray, t_a_cgl_2: np.ndarray) -> np.ndarray:
    """``T_{C2_cv<-C1_cv}`` from two ARCore poses (the COLMAP convention)."""
    a1 = fr.cv_from_gl(np.asarray(t_a_cgl_1).reshape(4, 4))
    a2 = fr.cv_from_gl(np.asarray(t_a_cgl_2).reshape(4, 4))
    return fr.se3_inverse(a2) @ a1


def angle_deg(a: np.ndarray, b: np.ndarray) -> float:
    c = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def rotation_err_deg(r1: np.ndarray, r2: np.ndarray) -> float:
    c = (np.trace(r1.T @ r2) - 1.0) / 2.0
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def vio_check(
    arcore: np.ndarray,
    est_r: np.ndarray,
    est_t: np.ndarray,
    path_m: float,
    cfg: MatchConfig,
) -> GateResult:
    """Compare an estimated ``cam2_from_cam1`` (rotation and unit translation)
    with the ARCore one."""
    rot_err = rotation_err_deg(arcore[:3, :3], est_r)
    sigma_rot = cfg.vio_rotation_sigma_deg + cfg.vio_rotation_sigma_deg_per_m * path_m
    ok = rot_err <= cfg.vio_gate_sigmas * sigma_rot
    baseline = float(np.linalg.norm(arcore[:3, 3]))
    dir_err = None
    if baseline >= cfg.vio_direction_min_baseline_m:
        dir_err = angle_deg(arcore[:3, 3], est_t)
        ok = ok and dir_err <= cfg.vio_gate_sigmas * cfg.vio_direction_sigma_deg
    return GateResult(ok, rot_err, dir_err, baseline, path_m)


def path_positions(kfs: list[Keyframe]) -> np.ndarray:
    """Path length walked since the session start, per keyframe, from the
    keyframe centres in time order (NaN without a pose)."""
    out = np.full(len(kfs), np.nan)
    by_session: dict[str, list[int]] = {}
    for i, k in enumerate(kfs):
        if k.T_A_Cgl is not None:
            by_session.setdefault(k.session, []).append(i)
    for idx in by_session.values():
        idx.sort(key=lambda i: kfs[i].t_ns)
        c = np.array([np.asarray(kfs[i].T_A_Cgl).reshape(4, 4)[:3, 3] for i in idx])
        steps = np.r_[0.0, np.linalg.norm(np.diff(c, axis=0), axis=1)]
        out[idx] = np.cumsum(steps)
    return out


def needs_gate(a: Keyframe, b: Keyframe, rule: str) -> bool:
    return (
        rule != SEQUENTIAL
        and a.session == b.session
        and a.T_A_Cgl is not None
        and b.T_A_Cgl is not None
    )


def camera(kf: Keyframe):
    import pycolmap

    return pycolmap.Camera(
        model="PINHOLE",
        width=kf.w,
        height=kf.h,
        params=[kf.fx, kf.fy, kf.cx, kf.cy],
    )


def match(pairs_txt: Path, local_h5: Path, cfg: MatchConfig, out: Path) -> Path:
    from hloc import match_features

    conf = match_features.confs[cfg.matcher]
    path = out / "matches.h5"
    match_features.match_from_paths(conf, pairs_txt, path, local_h5, local_h5)
    return path


def gate(
    kfs: list[Keyframe],
    names: list[str],
    rules: dict[tuple[int, int], str],
    local_h5: Path,
    matches_h5: Path,
    cfg: MatchConfig,
    out: Path,
) -> dict:
    import h5py
    import pycolmap
    from hloc.utils.io import find_pair

    path = path_positions(kfs)
    ransac = pycolmap.RANSACOptions(max_error=cfg.ransac_max_error_px)
    kept, judged = [], []
    counts = {"checked": 0, "rejected": 0, "too_few_matches": 0, "not_gated": 0}
    with (
        h5py.File(local_h5, "r") as feats,
        h5py.File(matches_h5, "r") as mfile,
    ):
        for (i, j), rule in sorted(rules.items()):
            a, b = kfs[i], kfs[j]
            if not cfg.vio_gate or not needs_gate(a, b, rule):
                counts["not_gated"] += 1
                kept.append((i, j))
                continue
            key, reverse = find_pair(mfile, names[i], names[j])
            m0 = mfile[key]["matches0"][()]
            idx = np.where(m0 != -1)[0]
            m = np.stack([idx, m0[idx]], -1)
            if reverse:
                m = np.flip(m, -1)
            if len(m) < cfg.vio_min_inliers:
                # Too weak to judge; geometric verification decides later.
                counts["too_few_matches"] += 1
                kept.append((i, j))
                continue
            p1 = feats[names[i]]["keypoints"][()][m[:, 0]].astype(np.float64) + 0.5
            p2 = feats[names[j]]["keypoints"][()][m[:, 1]].astype(np.float64) + 0.5
            est = pycolmap.estimate_relative_pose(camera(a), p1, camera(b), p2, ransac)
            if est is None or est["num_inliers"] < cfg.vio_min_inliers:
                counts["too_few_matches"] += 1
                kept.append((i, j))
                continue
            rel = est["cam2_from_cam1"]
            r = vio_check(
                arcore_cam2_from_cam1(a.T_A_Cgl, b.T_A_Cgl),
                rel.rotation.matrix(),
                np.asarray(rel.translation),
                float(abs(path[i] - path[j])),
                cfg,
            )
            counts["checked"] += 1
            judged.append(
                {
                    "i": i,
                    "j": j,
                    "rule": rule,
                    "ok": r.ok,
                    "inliers": int(est["num_inliers"]),
                    "rotation_err_deg": r.rotation_err_deg,
                    "direction_err_deg": r.direction_err_deg,
                    "baseline_m": r.baseline_m,
                    "path_m": r.path_m,
                }
            )
            if r.ok:
                kept.append((i, j))
            else:
                counts["rejected"] += 1
    (out / "pairs_gated.txt").write_text(
        "".join(f"{names[i]} {names[j]}\n" for i, j in kept), encoding="utf-8"
    )
    (out / "vio_gate.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in judged), encoding="utf-8"
    )
    rot = [x["rotation_err_deg"] for x in judged if x["ok"]]
    return {
        **counts,
        "pairs_in": len(rules),
        "pairs_kept": len(kept),
        "rotation_err_deg_p50_kept": float(np.median(rot)) if rot else None,
    }
