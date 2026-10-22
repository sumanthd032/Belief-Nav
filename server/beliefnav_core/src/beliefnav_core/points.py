"""Cleaning of a reconstruction's 3D points (Map Studio's 3D view; the
localization service can use the same rule, Step 9)."""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from beliefnav_core.config import PublishConfig


def keep_mask(
    xyz: np.ndarray,
    cameras: np.ndarray,
    track: np.ndarray,
    error: np.ndarray,
    cfg: PublishConfig,
) -> np.ndarray:
    """True for points to keep: within ``points_max_camera_m`` sideways (x, z)
    of a camera centre, and not a weak point (a short track with a large
    reprojection error)."""
    if len(xyz) == 0:
        return np.zeros(0, dtype=bool)
    if len(cameras) == 0:
        return np.ones(len(xyz), dtype=bool)
    near = cKDTree(cameras[:, [0, 2]]).query(xyz[:, [0, 2]])[0]
    weak = (track <= cfg.points_min_track) & (error > cfg.points_max_error_px)
    return (near <= cfg.points_max_camera_m) & ~weak
