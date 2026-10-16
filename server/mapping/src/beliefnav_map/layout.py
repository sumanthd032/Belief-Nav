"""Placing a floor over another of the same layout (S7.4b, D-0124).

Floors 4, 5 and 6 of the PJ block share one layout (D-0101), so a floor's
walked corridors overlay the reference floor's when the floor is placed
right. A grid of corridors also overlays itself after a half turn or a
shift by one corridor, so the overlay gives a few candidates, and the
stair bridges choose: a bridge linked to the floor runs on its own ARCore
track down to its start on the reference floor, and under the right
candidate that start lands where the reference floor's Wi-Fi heard the
bridge's first scans.

Only the 2D placement (a turn about +y and a shift) comes from the
overlay; the height comes from the agreeing bridges' climbs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from beliefnav_core.config import ReconstructionConfig


def rotation_2d(theta: float) -> np.ndarray:
    c, s = math.cos(theta), math.sin(theta)
    return np.array([[c, -s], [s, c]])


def rigid_2d(src: np.ndarray, tgt: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Rotation and shift with ``tgt ~ R src + t`` (least squares)."""
    ms, mt = src.mean(0), tgt.mean(0)
    u, _, vt = np.linalg.svd((tgt - mt).T @ (src - ms))
    r = u @ vt
    if np.linalg.det(r) < 0:
        u[:, -1] *= -1
        r = u @ vt
    return r, mt - r @ ms


@dataclass
class Candidate:
    r: np.ndarray  # 2x2, reference (x, z) <- frame (x, z)
    t: np.ndarray
    share: float  # share of the frame's path within layout_share_m
    median_m: float

    def apply(self, xz: np.ndarray) -> np.ndarray:
        return np.atleast_2d(xz) @ self.r.T + self.t


def normals(ref: np.ndarray, tree, k: int = 5) -> np.ndarray:
    """Unit normals of the reference path: across the local direction of
    its k nearest points."""
    _, idx = tree.query(ref, k=min(k, len(ref)))
    out = np.zeros_like(ref)
    for i, nb in enumerate(np.atleast_2d(idx)):
        pts = ref[nb] - ref[nb].mean(0)
        _, _, vt = np.linalg.svd(pts, full_matrices=False)
        out[i] = vt[-1]
    return out


def icp(
    path: np.ndarray, ref: np.ndarray, tree, cfg: ReconstructionConfig, nrm=None
) -> tuple[np.ndarray, float, float]:
    """Point-to-line ICP: only the offset across the reference corridor
    counts, so points may slide along a corridor (point-to-point ICP stalls
    half a sample off on evenly spaced corridor points)."""
    nrm = normals(ref, tree) if nrm is None else nrm
    cur = path.copy()
    for _ in range(cfg.layout_icp_iterations):
        d, idx = tree.query(cur)
        m = d < cfg.layout_icp_max_pair_m
        if m.sum() < 10:
            break
        p, q, n = cur[m], ref[idx[m]], nrm[idx[m]]
        c = p.mean(0)
        pc = p - c
        # Small rotation about c: p' = p + theta * J pc + t, J = [[0,-1],[1,0]].
        jp = np.c_[-pc[:, 1], pc[:, 0]]
        a = np.c_[(n * jp).sum(1), n]
        b = -(n * (p - q)).sum(1)
        x, *_ = np.linalg.lstsq(a, b, rcond=None)
        rot = rotation_2d(float(x[0]))
        cur = (cur - c) @ rot.T + c + x[1:]
        if abs(x[0]) < 1e-6 and np.linalg.norm(x[1:]) < 1e-4:
            break
    d, _ = tree.query(cur)
    return cur, float((d < cfg.layout_share_m).mean()), float(np.median(d))


def candidates(
    path: np.ndarray, ref: np.ndarray, cfg: ReconstructionConfig
) -> list[Candidate]:
    """Distinct placements of ``path`` over ``ref`` (both (x, z), thinned),
    best overlay first: ICP from a grid of turns and shifts."""
    from scipy.spatial import cKDTree

    tree = cKDTree(ref)
    nrm = normals(ref, tree)
    c, cr = path.mean(0), ref.mean(0)
    found = []
    steps = np.arange(
        -cfg.layout_shift_range_m,
        cfg.layout_shift_range_m + 1e-9,
        cfg.layout_shift_step_m,
    )
    for deg in np.arange(0.0, 360.0, cfg.layout_rot_step_deg):
        rot = rotation_2d(math.radians(deg))
        for sx in steps:
            for sz in steps:
                start = (path - c) @ rot.T + cr + [sx, sz]
                cur, share, med = icp(start, ref, tree, cfg, nrm)
                found.append((share, med, cur))
    found.sort(key=lambda f: -f[0])
    out: list[Candidate] = []
    for share, med, cur in found:
        if share < cfg.layout_min_share:
            break
        r, t = rigid_2d(path, cur)
        cand = Candidate(r, t, share, med)
        if all(
            np.linalg.norm(cand.apply(c) - o.apply(c)) > cfg.layout_distinct_m
            or abs(_angle(cand.r) - _angle(o.r)) > 20.0
            for o in out
        ):
            out.append(cand)
        if len(out) == cfg.layout_candidates:
            break
    return out


def _angle(r: np.ndarray) -> float:
    return math.degrees(math.atan2(r[1, 0], r[0, 0])) % 360.0


def to_4x4(cand: Candidate, dy: float) -> np.ndarray:
    """The 3D transform of a 2D placement in (x, z) with a height offset.
    (x, z) rotate as a 2D vector; rot_y(a) maps (x, z) to
    (x cos a + z sin a, -x sin a + z cos a), the transpose."""
    m = np.eye(4)
    m[0, 0], m[0, 2] = cand.r[0, 0], cand.r[0, 1]
    m[2, 0], m[2, 2] = cand.r[1, 0], cand.r[1, 1]
    m[0, 3], m[2, 3] = cand.t
    m[1, 3] = dy
    return m
