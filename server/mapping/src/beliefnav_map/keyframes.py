"""Keyframe selection (S7.2, P2.1; docs/08 §4.1).

From each session keep an image frame when ARCore was tracking, its
sharpness is above the session's 20th percentile, and the camera moved at
least 0.30 m or turned at least 10 degrees since the last kept frame. A
gap with no sharp frame (a blurred landing turn) still gets its sharpest
frame once it grows past a set distance, turn or time, so the chain of
matches is never cut (E-06-02). Each keyframe carries its pose, intrinsics,
floor label, sharpness and tracking segment (a new segment starts after
each tracking loss); the output is one JSON line per keyframe
(``keyframes.jsonl``).

On the JPEG path the images are the session's own files. On the recording
path (T9) every tracked video frame is a candidate: the MP4 is decoded once
for sharpness and once more to write the kept frames as JPEG files into the
stage folder (``images/<session>/<t_ns>.jpg``).
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from beliefnav_core.config import KeyframeConfig
from beliefnav_core.schemas import capture
from beliefnav_map import recording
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
    # Tracking segment within the session (0 before the first loss).
    segment: int = 0

    @property
    def frame(self) -> str:
        """The ARCore frame this keyframe's pose lives in: one per session,
        split at tracking losses."""
        return self.session if self.segment == 0 else f"{self.session}#{self.segment}"


def rotation_deg(a: np.ndarray, b: np.ndarray) -> float:
    c = (np.trace(a[:3, :3].T @ b[:3, :3]) - 1.0) / 2.0
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def _jpeg_sharpness(s: Session, cfg: KeyframeConfig) -> dict[int, float]:
    from PIL import Image

    sharp = {}
    for k, name in enumerate(s.image):
        if name and s.tracking[k]:
            with Image.open(s.path / "images" / name) as im:
                sharp[k] = sharpness(_gray(im, cfg.sharpness_width_px))
    return sharp


def _recording_frames(s: Session) -> Iterator[tuple[int, object]]:
    """(frame index, ``av.VideoFrame``) of the tracked frames of the MP4."""
    mp4 = s.path / recording.RECORDING
    track = recording.read_track(mp4)
    index = {int(t): k for k, t in enumerate(s.t_ns)}
    for time, frame in recording.frames(mp4):
        k = index.get(track.get(time, -1))
        if k is not None and s.tracking[k]:
            yield k, frame


def _recording_sharpness(s: Session, cfg: KeyframeConfig) -> dict[int, float]:
    from PIL import Image

    return {
        k: sharpness(
            _gray(Image.fromarray(f.to_ndarray(format="gray")), cfg.sharpness_width_px)
        )
        for k, f in _recording_frames(s)
    }


def _write_recording_frames(s: Session, ks: set[int], out: Path) -> dict[int, Path]:
    folder = out / "images" / s.meta.session_id
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for k, f in _recording_frames(s):
        if k in ks and k not in paths:
            paths[k] = folder / f"{int(s.t_ns[k])}.jpg"
            f.to_image().save(paths[k], quality=recording.JPEG_QUALITY)
    if len(paths) != len(ks):
        raise RuntimeError(
            f"{s.meta.session_id}: {len(ks) - len(paths)} keyframes not found "
            "on the second pass over the MP4"
        )
    return paths


def choose(
    s: Session, sharp: dict[int, float], cfg: KeyframeConfig
) -> tuple[list[int], dict]:
    """The motion and blur rule on the candidate frames, in time order."""
    candidates = sorted(sharp, key=lambda k: s.t_ns[k])
    cut = (
        float(np.percentile(list(sharp.values()), cfg.sharpness_percentile))
        if sharp
        else 0.0
    )
    kept: list[int] = []
    last = None
    last_t = 0
    pending = None  # sharpest blurred frame since the last keyframe
    rejected = {"blur": 0, "too_close": 0}
    filled = 0
    segments = tracking_segments(s, cfg)
    for k in candidates:
        pose = s.poses[k]
        if kept and segments[k] != segments[kept[-1]]:
            # A new segment is aligned on its own; it starts from scratch.
            last, pending = None, None
        if last is not None and pending is not None:
            moved = float(np.linalg.norm(pose[:3, 3] - last[:3, 3]))
            waited = (s.t_ns[k] - last_t) / 1e9
            if (
                moved > cfg.gap_max_move_m
                or rotation_deg(last, pose) > cfg.gap_max_rotation_deg
                or waited > cfg.gap_max_s
            ):
                last, last_t = s.poses[pending], s.t_ns[pending]
                kept.append(pending)
                rejected["blur"] -= 1
                filled += 1
                pending = None
        if sharp[k] < cut:
            rejected["blur"] += 1
            if pending is None or sharp[k] > sharp[pending]:
                pending = k
            continue
        if last is not None:
            moved = float(np.linalg.norm(pose[:3, 3] - last[:3, 3]))
            turned = rotation_deg(last, pose)
            if moved < cfg.min_move_m and turned < cfg.min_rotation_deg:
                rejected["too_close"] += 1
                continue
        last, last_t = pose, s.t_ns[k]
        pending = None
        kept.append(k)
    path = np.array([s.poses[k][:3, 3] for k in candidates]) if candidates else None
    stats = {
        "session": s.meta.session_id,
        "path": s.meta.path.value,
        "image_frames": len(sharp),
        "tracked_images": len(candidates),
        "keyframes": len(kept),
        "rejected": rejected,
        "gap_filled": filled,
        "sharpness_cut": cut,
        "path_m": float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum())
        if path is not None and len(path) > 1
        else 0.0,
    }
    return kept, stats


def select(
    s: Session, cfg: KeyframeConfig, out: Path | None = None
) -> tuple[list[Keyframe], dict]:
    """``out`` is the stage folder; the recording path writes its images there."""
    is_recording = s.meta.path == capture.CapturePath.RECORDING
    if is_recording and out is None:
        raise ValueError(f"{s.meta.session_id}: the recording path needs a folder")
    sharp = _recording_sharpness(s, cfg) if is_recording else _jpeg_sharpness(s, cfg)
    ks, stats = choose(s, sharp, cfg)
    if not is_recording:
        stats["image_frames"] = len([x for x in s.image if x])
    if is_recording:
        images = _write_recording_frames(s, set(ks), out)
    else:
        images = {k: s.path / "images" / s.image[k] for k in ks}
    floors = floor_labels(s)
    segments = tracking_segments(s, cfg)
    kept = []
    for k in ks:
        k_int = s.image_intrinsics[k]
        kept.append(
            Keyframe(
                id=f"{s.meta.session_id}/{int(s.t_ns[k])}",
                session=s.meta.session_id,
                t_ns=int(s.t_ns[k]),
                image=str(images[k]),
                floor=floors[k],
                T_A_Cgl=s.poses[k].reshape(-1).tolist(),
                fx=k_int.fx,
                fy=k_int.fy,
                cx=k_int.cx,
                cy=k_int.cy,
                w=k_int.w,
                h=k_int.h,
                sharpness=sharp[k],
                segment=int(segments[k]),
            )
        )
    stats["segments"] = int(segments.max()) + 1 if len(segments) else 0
    return kept, stats


def tracking_segments(s: Session, cfg: KeyframeConfig) -> np.ndarray:
    """Per frame, the number of tracking losses of at least
    ``segment_min_loss_s`` before it."""
    seg = np.zeros(len(s.t_ns), dtype=np.int64)
    n, last_tracked, lost = 0, None, False
    for k in range(len(s.t_ns)):
        if not s.tracking[k]:
            lost = True
            continue
        if lost and last_tracked is not None:
            gap = (s.t_ns[k] - s.t_ns[last_tracked]) / 1e9
            if gap >= cfg.segment_min_loss_s:
                n += 1
        lost = False
        last_tracked = k
        seg[k] = n
    return seg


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
