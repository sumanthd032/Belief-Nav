"""Geometry of the localization pipeline (docs/06 §3.2): place clustering
of the retrieval list, the gravity gate, the pose covariance and the merge
of duplicate hypotheses. Pure numpy, no models."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from beliefnav_core import frames as fr


@dataclass
class Cluster:
    floor: int
    place: str
    keyframes: list[int]  # indices into the map index, best score first
    best_sim: float


def place_clusters(
    top: np.ndarray,
    sims: np.ndarray,
    floors: np.ndarray,
    places: list[str],
    max_clusters: int,
    per_cluster: int,
) -> list[Cluster]:
    """Group the retrieved keyframes ``top`` (best first, with similarities
    ``sims``) by (floor, place) and keep at most ``max_clusters``, always
    including the best cluster of every floor that appears, so the other
    floor's hypothesis stays alive (docs/06 §3.2 step 3)."""
    groups: dict[tuple[int, str], Cluster] = {}
    order: list[tuple[int, str]] = []
    for j, s in zip(top, sims, strict=True):
        key = (int(floors[j]), places[j])
        if key not in groups:
            groups[key] = Cluster(key[0], key[1], [], float(s))
            order.append(key)
        if len(groups[key].keyframes) < per_cluster:
            groups[key].keyframes.append(int(j))
    chosen: list[tuple[int, str]] = []
    for f in dict.fromkeys(k[0] for k in order):
        chosen.append(next(k for k in order if k[0] == f))
    for k in order:
        if len(chosen) >= max_clusters:
            break
        if k not in chosen:
            chosen.append(k)
    chosen.sort(key=lambda k: -groups[k].best_sim)
    return [groups[k] for k in chosen[: max(max_clusters, 1)]]


def alias_margin(sims: np.ndarray, top_floors: np.ndarray, floor: int) -> float:
    """Best retrieval similarity on ``floor`` minus the best on any other
    floor (the best on ``floor`` when no other floor was retrieved)."""
    same = sims[top_floors == floor]
    other = sims[top_floors != floor]
    best = float(same.max()) if len(same) else 0.0
    return best - (float(other.max()) if len(other) else 0.0)


def gravity_error_deg(r_m_ccv: np.ndarray, gravity_cgl: np.ndarray) -> float:
    """Angle between the gravity the pose predicts in the camera and the
    phone's measured gravity (C_gl, from ARCore), in degrees."""
    g_cv = fr.F4[:3, :3] @ np.asarray(gravity_cgl, float)
    g_cv /= max(float(np.linalg.norm(g_cv)), 1e-12)
    predicted = np.asarray(r_m_ccv, float).T @ fr.GRAVITY_DIR
    return math.degrees(math.acos(float(np.clip(predicted @ g_cv, -1.0, 1.0))))


def _project(
    c: np.ndarray, r_m_c: np.ndarray, pts: np.ndarray, k: np.ndarray
) -> np.ndarray:
    xc = (pts - c) @ r_m_c  # R^T (X - c) for every row
    uv = xc[:, :2] / xc[:, 2:3]
    return uv * [k[0], k[1]] + [k[2], k[3]]


def _rotation(w: np.ndarray) -> np.ndarray:
    th = float(np.linalg.norm(w))
    if th < 1e-12:
        return np.eye(3)
    a = w / th
    ax = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(th) * ax + (1 - math.cos(th)) * ax @ ax


def pose_covariance(
    t_m_ccv: np.ndarray,
    pts3d: np.ndarray,
    pts2d: np.ndarray,
    intrinsics: tuple[float, float, float, float],
    step: float = 1e-6,
) -> tuple[np.ndarray, float]:
    """``cov6 = sigma^2 (J^T J)^-1`` over (x, y, z, rx, ry, rz): the camera
    position in M and a small rotation of the camera about the M axes
    (docs/06 §2.2, §3.2 step 6), with sigma the robust residual scale
    (1.4826 times the median absolute residual). Returns (cov6, sigma_px)."""
    c0 = np.asarray(t_m_ccv, float)[:3, 3]
    r0 = np.asarray(t_m_ccv, float)[:3, :3]
    k = np.asarray(intrinsics, float)
    base = _project(c0, r0, pts3d, k)
    res = (base - pts2d).ravel()
    sigma = 1.4826 * float(np.median(np.abs(res)))
    sigma = max(sigma, 1e-3)
    jac = np.zeros((res.size, 6))
    for i in range(6):
        d = np.zeros(6)
        d[i] = step
        plus = _project(c0 + d[:3], _rotation(d[3:]) @ r0, pts3d, k).ravel()
        minus = _project(c0 - d[:3], _rotation(-d[3:]) @ r0, pts3d, k).ravel()
        jac[:, i] = (plus - minus) / (2 * step)
    info = jac.T @ jac
    cov = sigma**2 * np.linalg.pinv(info)
    return 0.5 * (cov + cov.T), sigma


@dataclass
class Candidate:
    t_m_ccv: np.ndarray
    floor: int
    inliers: int
    extra: dict = field(default_factory=dict)


def merge_duplicates(
    cands: list[Candidate], distance_m: float, angle_deg: float
) -> list[Candidate]:
    """Keep one candidate per pose: two candidates on the same floor closer
    than ``distance_m`` and ``angle_deg`` are one hypothesis, found through
    two neighbouring places; the one with more inliers stays."""
    kept: list[Candidate] = []
    for c in sorted(cands, key=lambda c: -c.inliers):
        dup = False
        for k in kept:
            if k.floor != c.floor:
                continue
            dist = np.linalg.norm(k.t_m_ccv[:3, 3] - c.t_m_ccv[:3, 3])
            rel = k.t_m_ccv[:3, :3].T @ c.t_m_ccv[:3, :3]
            ang = math.degrees(math.acos(np.clip((np.trace(rel) - 1) / 2, -1, 1)))
            if dist < distance_m and ang < angle_deg:
                dup = True
                break
        if not dup:
            kept.append(c)
    return kept
