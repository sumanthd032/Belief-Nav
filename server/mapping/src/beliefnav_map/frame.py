"""The building's map frame M (docs/08 §4.5, D-0117).

A reconstructed model sits in the ARCore frame of its largest session. M
puts the origin on the walking surface at a named place and turns the model
about +y so a main corridor runs along +x:

- origin: the mean of the lift-door taps made within ``origin_window_s``
  after the POI tap whose note contains ``origin_poi_note``, lowered by the
  camera height to the floor;
- +x: horizontal, towards the mean of that session's other lift-door taps
  on the same floor (the lobby at the other end of the corridor).

Taps are carried into the model by their ARCore frame's alignment
(``reconstruction.json``). ``T_M_from_model`` is a rigid turn about +y and a
shift, so the model stays metric with gravity along -y.
"""

from __future__ import annotations

import math

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import FrameConfig
from beliefnav_core.schemas import capture
from beliefnav_map.keyframes import Keyframe
from beliefnav_map.session import Session, floor_labels


def tap_position(s: Session, a: capture.Annotation) -> tuple[np.ndarray, int]:
    """Camera centre (ARCore) at the tap and the frame index nearest to it."""
    k = int(np.argmin(np.abs(s.t_ns - a.t_ns)))
    pose = np.asarray(a.T_A_Cgl).reshape(4, 4) if a.T_A_Cgl is not None else s.poses[k]
    return pose[:3, 3], k


def frame_key(s: Session, k: int, kfs: list[Keyframe]) -> str:
    """The ARCore frame (session segment) of frame ``k``: that of the
    session's keyframe nearest in time."""
    own = [x for x in kfs if x.session == s.meta.session_id]
    near = min(own, key=lambda x: abs(x.t_ns - int(s.t_ns[k])))
    return near.frame


def lobby_taps(s: Session, cfg: FrameConfig) -> tuple[list, list]:
    """(origin lobby taps, other lift-door taps on the origin floor)."""
    note = (cfg.origin_poi_note or "").lower()
    pois = [
        a
        for a in s.annotations
        if a.kind == capture.AnnotationKind.POI and note in (a.note or "").lower()
    ]
    if not pois:
        return [], []
    t0 = pois[0].t_ns
    window = cfg.origin_window_s * 1e9
    lifts = [a for a in s.annotations if a.kind == capture.AnnotationKind.LIFT_DOOR]
    origin = [a for a in lifts if 0 <= a.t_ns - t0 <= window]
    return origin, [a for a in lifts if a not in origin]


def to_model(p_arcore: np.ndarray, frame: str, alignment: dict) -> np.ndarray:
    m_from_a = np.linalg.inv(np.asarray(alignment["sessions"][frame]["A_from_M"]))
    return m_from_a[:3, :3] @ p_arcore + m_from_a[:3, 3]


def define(
    sessions: list[Session],
    kfs: list[Keyframe],
    alignment: dict,
    floor_heights: dict[int, float],
    cfg: FrameConfig,
) -> dict:
    """``T_M_from_model`` and where it came from. ``floor_heights`` are the
    median camera heights per floor in the model (from QA)."""
    if not cfg.origin_poi_note:
        return {
            "T_M_from_model": np.eye(4).tolist(),
            "anchor": None,
            "camera_height_m": cfg.camera_height_m,
            "floor_y_m": {
                str(f): float(h - cfg.camera_height_m) for f, h in floor_heights.items()
            },
        }
    for s in sessions:
        origin, others = lobby_taps(s, cfg)
        if not origin:
            continue
        labels = floor_labels(s)

        def place(a, s=s, labels=labels):
            p, k = tap_position(s, a)
            return to_model(p, frame_key(s, k, kfs), alignment), labels[k]

        o = [place(a) for a in origin]
        floor = o[0][1]
        o_xyz = np.mean([p for p, _ in o], axis=0)
        far = [
            p
            for p, f in map(place, others)
            if f == floor and np.linalg.norm((p - o_xyz)[[0, 2]]) > cfg.min_axis_m
        ]
        if not far:
            raise ValueError(f"{s.meta.session_id}: no lift-door taps to set +x")
        axis = np.mean(far, axis=0) - o_xyz
        yaw = math.atan2(-axis[2], axis[0])  # angle of the axis from +x about +y
        r = fr.rot_y(-yaw)
        origin_floor = o_xyz - [0.0, cfg.camera_height_m, 0.0]
        t = np.eye(4)
        t[:3, :3] = r
        t[:3, 3] = -r @ origin_floor
        return {
            "T_M_from_model": t.tolist(),
            "anchor": {
                "session": s.meta.session_id,
                "floor": floor,
                "poi_note": cfg.origin_poi_note,
                "origin_taps": len(o),
                "axis_taps": len(far),
                "origin_model": origin_floor.tolist(),
                "axis_length_m": float(np.linalg.norm(axis[[0, 2]])),
            },
            "camera_height_m": cfg.camera_height_m,
            "floor_y_m": {
                str(f): float(h - cfg.camera_height_m - origin_floor[1])
                for f, h in floor_heights.items()
            },
        }
    raise ValueError(f"no session has a POI tap noting {cfg.origin_poi_note!r}")


def apply(t: np.ndarray, p: np.ndarray) -> np.ndarray:
    return np.asarray(p) @ t[:3, :3].T + t[:3, 3]


def tap_target(
    camera_m: np.ndarray, points_m: np.ndarray, floor_y: float, cfg
) -> np.ndarray | None:
    """The point on the floor below the surface the camera faces: camera pose
    ``camera_m`` (T_M_Cgl, 4 x 4, OpenGL camera looking along minus z),
    ``points_m`` the model's 3D points in M (N x 3). None when too few points
    lie ahead. ``cfg`` is a NavGraphConfig."""
    c = camera_m[:3, 3]
    r = camera_m[:3, :3]
    if abs(math.cos(fr.view_pitch(r))) < 1e-6:  # straight up or down: no heading
        return None
    f = fr.view_direction(fr.view_heading(r))
    lo, hi = cfg.tap_target_height_m
    q = points_m[(points_m[:, 1] >= floor_y + lo) & (points_m[:, 1] <= floor_y + hi)]
    v = q - c
    v[:, 1] = 0.0
    d = np.linalg.norm(v, axis=1)
    ok = (d >= cfg.tap_target_min_m) & (d <= cfg.tap_target_max_m)
    cos = (v[ok] @ f) / d[ok]
    near = d[ok][cos >= math.cos(math.radians(cfg.tap_target_cone_deg))]
    if len(near) < cfg.tap_target_min_points:
        return None
    r = float(np.percentile(near, cfg.tap_target_percentile))
    return np.array([c[0] + f[0] * r, floor_y, c[2] + f[2] * r])


def tap_pose_in_map(
    s: Session,
    a: capture.Annotation,
    kfs: list[Keyframe],
    alignment: dict,
    t_m_from_model: np.ndarray,
) -> np.ndarray:
    """The camera pose T_M_Cgl at a tap."""
    k = int(np.argmin(np.abs(s.t_ns - a.t_ns)))
    pose = np.asarray(a.T_A_Cgl).reshape(4, 4) if a.T_A_Cgl is not None else s.poses[k]
    frame = frame_key(s, k, kfs)
    m_from_a = np.linalg.inv(np.asarray(alignment["sessions"][frame]["A_from_M"]))
    return t_m_from_model @ m_from_a @ pose


def tap_in_map(
    s: Session,
    a: capture.Annotation,
    kfs: list[Keyframe],
    alignment: dict,
    t_m_from_model: np.ndarray,
) -> tuple[np.ndarray, int]:
    """A tap's camera centre in M and the frame index nearest to it."""
    p, k = tap_position(s, a)
    return apply(t_m_from_model, to_model(p, frame_key(s, k, kfs), alignment)), k
