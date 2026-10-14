"""Keyframe selection (S7.2, P2.1; docs/08 §4.1).

From each session keep an image frame when ARCore was tracking, its
sharpness is above the session's 20th percentile, and the camera moved at
least 0.30 m or turned at least 10 degrees since the last kept frame. Each
keyframe carries its pose, intrinsics, floor label and sharpness; the output
is one JSON line per keyframe (``keyframes.jsonl``).

Sessions recorded as MP4 (the recording path, T9) are not read yet: their
frames come from the video by timestamp, which waits for the real scans.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from beliefnav_core.config import KeyframeConfig
from beliefnav_core.schemas import capture
from beliefnav_map.session import Session, floor_labels
from beliefnav_map.validate import _gray, sharpness


@dataclass
class Keyframe:
    id: str
    session: str
    t_ns: int
    image: str  # absolute path
    floor: int | None
    T_A_Cgl: list[float] | None  # row-major 4x4; None for a plain video
    fx: float
    fy: float
    cx: float
    cy: float
    w: int
    h: int
    sharpness: float
    # False when fx to cy are only a first guess for the bundle adjustment.
    intrinsics_known: bool = True


def rotation_deg(a: np.ndarray, b: np.ndarray) -> float:
    c = (np.trace(a[:3, :3].T @ b[:3, :3]) - 1.0) / 2.0
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def select(s: Session, cfg: KeyframeConfig) -> tuple[list[Keyframe], dict]:
    if s.meta.path == capture.CapturePath.RECORDING:
        raise NotImplementedError(
            f"{s.meta.session_id}: keyframes from an MP4 recording are not read yet"
        )
    from PIL import Image

    floors = floor_labels(s)
    candidates = [k for k, name in enumerate(s.image) if name and s.tracking[k]]
    sharp = {}
    for k in candidates:
        with Image.open(s.path / "images" / s.image[k]) as im:
            sharp[k] = sharpness(_gray(im, cfg.sharpness_width_px))
    cut = (
        float(np.percentile(list(sharp.values()), cfg.sharpness_percentile))
        if sharp
        else 0.0
    )
    kept: list[Keyframe] = []
    last = None
    rejected = {"blur": 0, "too_close": 0}
    for k in candidates:
        if sharp[k] < cut:
            rejected["blur"] += 1
            continue
        pose = s.poses[k]
        if last is not None:
            moved = float(np.linalg.norm(pose[:3, 3] - last[:3, 3]))
            turned = rotation_deg(last, pose)
            if moved < cfg.min_move_m and turned < cfg.min_rotation_deg:
                rejected["too_close"] += 1
                continue
        last = pose
        k_int = s.image_intrinsics[k]
        kept.append(
            Keyframe(
                id=f"{s.meta.session_id}/{int(s.t_ns[k])}",
                session=s.meta.session_id,
                t_ns=int(s.t_ns[k]),
                image=str(s.path / "images" / s.image[k]),
                floor=floors[k],
                T_A_Cgl=pose.reshape(-1).tolist(),
                fx=k_int.fx,
                fy=k_int.fy,
                cx=k_int.cx,
                cy=k_int.cy,
                w=k_int.w,
                h=k_int.h,
                sharpness=sharp[k],
            )
        )
    path = np.array([s.poses[k][:3, 3] for k in candidates]) if candidates else None
    stats = {
        "session": s.meta.session_id,
        "image_frames": len([x for x in s.image if x]),
        "tracked_images": len(candidates),
        "keyframes": len(kept),
        "rejected": rejected,
        "sharpness_cut": cut,
        "path_m": float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum())
        if path is not None and len(path) > 1
        else 0.0,
    }
    return kept, stats


def write(keyframes: list[Keyframe], path: Path) -> None:
    path.write_text(
        "".join(json.dumps(asdict(k)) + "\n" for k in keyframes), encoding="utf-8"
    )


def read(path: Path) -> list[Keyframe]:
    return [
        Keyframe(**json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
