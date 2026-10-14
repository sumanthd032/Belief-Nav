"""Keyframes from a plain video without AR poses (S7.4, D-0098).

A phone video (such as the PJ corridor walk) has no ARCore poses, gravity or
calibrated intrinsics, so the motion rule of ``keyframes.select`` cannot run.
Instead the video is cut into windows of ``fps / keyframes_per_s`` frames and
the sharpest frame of each window is kept. The frames are written as JPEG
files into the stage folder, and the keyframes carry no pose and only a guess
of the intrinsics, which the bundle adjustment refines.

The reconstruction of such a video has no metric scale and no gravity; it
checks the matching and the mapper on real PJ images, nothing more.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from beliefnav_core.config import VideoKeyframeConfig
from beliefnav_map.keyframes import Keyframe
from beliefnav_map.validate import _gray, sharpness

JPEG_QUALITY = 95


def window_size(fps: float, cfg: VideoKeyframeConfig) -> int:
    return max(1, round(fps / cfg.keyframes_per_s))


def select(video: Path, cfg: VideoKeyframeConfig, out: Path) -> tuple[list, dict]:
    import cv2
    from PIL import Image

    video = Path(video)
    name = video.stem
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError(f"{video}: cannot open the video")
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    window = window_size(fps, cfg)
    images = out / "images" / name
    images.mkdir(parents=True, exist_ok=True)

    kept: list[Keyframe] = []
    best: tuple[float, int, np.ndarray] | None = None
    size = None
    index = 0

    def flush() -> None:
        score, k, bgr = best
        h, w = bgr.shape[:2]
        f = cfg.focal_guess * max(w, h)
        path = images / f"{k:06d}.jpg"
        cv2.imwrite(str(path), bgr, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        kept.append(
            Keyframe(
                id=f"{name}/{k}",
                session=name,
                t_ns=round(k * 1e9 / fps),
                image=str(path),
                floor=cfg.floor,
                T_A_Cgl=None,
                fx=f,
                fy=f,
                cx=w / 2.0,
                cy=h / 2.0,
                w=w,
                h=h,
                sharpness=score,
                intrinsics_known=False,
            )
        )

    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        size = bgr.shape[1], bgr.shape[0]
        rgb = Image.fromarray(bgr[:, :, ::-1])
        score = sharpness(_gray(rgb, cfg.sharpness_width_px))
        if best is None or score > best[0]:
            best = (score, index, bgr)
        index += 1
        if index % window == 0:
            flush()
            best = None
    if best is not None:
        flush()
    cap.release()
    if not kept:
        raise ValueError(f"{video}: no frames could be read")
    stats = {
        "session": name,
        "video_frames": index,
        "fps": fps,
        "window_frames": window,
        "keyframes": len(kept),
        "size": list(size),
        "duration_s": index / fps,
    }
    return kept, stats
