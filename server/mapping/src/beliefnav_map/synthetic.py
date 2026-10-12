"""Synthetic capture sessions for tests: the real folder layout and contracts,
with a camera that walks a straight corridor.

Faults can be injected where the validator and the later stages must notice
them: dropped frames, tracking losses, blurred images, floor taps and stair
taps. The device and camera fields come from the contract's example payload.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.paths import repo_root
from beliefnav_core.schemas import capture

FRAME_NS = 33_333_333


@dataclass
class Spec:
    session_id: str = "20261012T120000Z-SYNTH"
    kind: capture.SessionKind = capture.SessionKind.MAPPING
    start_floor: int = 5
    frames: int = 300
    speed_m_s: float = 0.8
    floor_height_m: float = 0.0
    image_every: int = 6
    image_size: tuple[int, int] = (160, 90)
    drops_at: list[int] = field(default_factory=list)  # frame k comes 3 intervals late
    lost: range = range(0)  # frames not tracked
    blurred: list[int] = field(default_factory=list)  # frames whose image is blurred
    annotations: list[tuple[int, capture.AnnotationKind, int | None]] = field(
        default_factory=list
    )
    depth: bool = True
    depth_lag_frames: int = 1
    imu_hz: float = 200.0
    summary: bool = True
    seed: int = 0


def _example(name: str) -> dict:
    p = repo_root() / "fixtures/payloads/capture" / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _image(rng: np.random.Generator, size: tuple[int, int], blurred: bool):
    from PIL import Image, ImageFilter

    w, h = size
    tex = rng.integers(0, 256, (h // 4, w // 4), dtype=np.uint8)
    im = Image.fromarray(tex).resize((w, h), Image.NEAREST).convert("RGB")
    return im.filter(ImageFilter.GaussianBlur(4)) if blurred else im


def pose(k: int, spec: Spec) -> np.ndarray:
    """Camera walking along +x at chest height, looking along +x (C_gl looks
    down -z, so a yaw of -90 degrees turns it to +x)."""
    x = spec.speed_m_s * k * FRAME_NS / 1e9
    return fr.se3(fr.rot_y(-math.pi / 2), [x, 1.4 + spec.floor_height_m, 0.0])


def write(root: Path, spec: Spec | None = None) -> Path:
    spec = spec or Spec()
    rng = np.random.default_rng(spec.seed)
    d = root / f"session_{spec.session_id}"
    (d / "images").mkdir(parents=True, exist_ok=True)
    if spec.depth:
        (d / "depth").mkdir(exist_ok=True)
    meta = _example("CaptureSession.ended")
    meta.update(
        session_id=spec.session_id,
        kind=spec.kind.value,
        start_floor=spec.start_floor,
        image_every_frames=spec.image_every,
        depth=spec.depth,
    )
    (d / "session.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    template = _example("CaptureFrame.tracking")
    t, lines, times = 1_000_000_000_000, [], []
    for k in range(spec.frames):
        t += FRAME_NS * (3 if k in spec.drops_at else 1)
        times.append(t)
        f = dict(template)
        f["t_ns"] = t
        f["T_A_Cgl"] = fr.to_row_major(pose(k, spec))
        tracked = k not in spec.lost
        f["tracking"] = "TRACKING" if tracked else "PAUSED"
        f["failure"] = None if tracked else "INSUFFICIENT_FEATURES"
        f["image"] = None
        f["depth"] = None
        f["depth_t_ns"] = None
        if k % spec.image_every == 0:
            name = f"{t}.jpg"
            _image(rng, spec.image_size, k in spec.blurred).save(
                d / "images" / name, quality=90
            )
            f["image"] = name
        if spec.depth and k % spec.image_every == 0 and k >= spec.depth_lag_frames:
            f["depth"] = str(t)
            f["depth_t_ns"] = times[k - spec.depth_lag_frames]
        lines.append(json.dumps(f))
    (d / "frames.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    anns = []
    for k, kind, floor in spec.annotations:
        a = {"t_ns": times[k], "kind": kind.value, "floor": floor}
        anns.append(json.dumps(capture.Annotation.model_validate(a).to_json_dict()))
    (d / "annotations.jsonl").write_text(
        "\n".join(anns) + ("\n" if anns else ""), encoding="utf-8"
    )
    t0, t1 = times[0], times[-1]
    rows = ["sensor,t_boot_ns,x,y,z"]
    step = int(1e9 / spec.imu_hz)
    for s in ("A", "G"):
        rows += [f"{s},{tt},0.0,9.81,0.0" for tt in range(t0, t1, step)]
    rows += [f"M,{tt},20.0,0.0,40.0" for tt in range(t0, t1, step * 2)]
    (d / "imu.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    clock = [{"boot_ns": t0, "mono_ns": t0 - 10**9, "arcore_ns": t0}]
    (d / "clock.jsonl").write_text(
        "\n".join(json.dumps(c) for c in clock) + "\n", encoding="utf-8"
    )
    if spec.summary:
        summary = _example("CaptureSummary.thirty_minutes")
        summary.update(
            session_id=spec.session_id,
            duration_s=(t1 - t0) / 1e9,
            frames=spec.frames,
            dropped_frames=len(spec.drops_at),
        )
        (d / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return d
