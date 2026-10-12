"""LaMAR raw iPhone sessions as BeliefNav capture sessions (D-0094).

The pipeline reads only the ``capture`` contracts, so public data is converted
once into that format and goes through every stage like a phone session.

LaMAR's raw iOS layout (checked on the CAB sessions): text files with
microsecond timestamps; ``trajectories.txt`` holds ARKit's camera pose as
``T_{W<-C_cv}`` (quaternion w, x, y, z and translation), with W y-up and the
camera axes in the OpenCV convention (x right, y down, z forward). ARKit's
world is gravity-aligned with +y up, like ARCore's, so W plays the role of
our A, and ``T_{A<-C_gl} = T_{A<-C_cv} F`` (``frames.gl_from_cv``).

    python -m beliefnav_map.lamar SRC_SESSION DST_ROOT [--floor N]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.schemas import capture
from beliefnav_core.schemas.api import Intrinsics

US = 1000  # nanoseconds per microsecond
G = 9.80665


def _rows(path: Path) -> list[list[str]]:
    if not path.exists():
        return []
    return [
        [x.strip() for x in line.split(",")]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]


def convert(
    src: Path, dst_root: Path, start_floor: int = 0, building: str = "lamar_cab"
) -> Path:
    src = Path(src)
    name = src.name
    session_id = name.replace(".", "-")
    d = Path(dst_root) / f"session_{session_id}"
    if d.exists():
        shutil.rmtree(d)
    (d / "images").mkdir(parents=True)

    poses = {
        int(r[0]): fr.se3(
            fr.rotation_from_quaternion(
                [float(r[3]), float(r[4]), float(r[5]), float(r[2])]
            ),
            [float(r[6]), float(r[7]), float(r[8])],
        )
        for r in _rows(src / "trajectories.txt")
    }
    sensors = {r[0]: r for r in _rows(src / "sensors.txt") if r[2] == "camera"}
    frames, sizes = [], set()
    for t_us_s, sensor_id, rel in _rows(src / "images.txt"):
        t_us = int(t_us_s)
        if t_us not in poses or sensor_id not in sensors:
            continue
        _, _, _, model, w, h, fx, fy, cx, cy = sensors[sensor_id][:10]
        if model != "PINHOLE":
            raise ValueError(f"{sensor_id}: camera model {model}, expected PINHOLE")
        k = Intrinsics(
            fx=float(fx), fy=float(fy), cx=float(cx), cy=float(cy), w=int(w), h=int(h)
        )
        sizes.add((int(w), int(h)))
        t_ns = t_us * US
        image = f"{t_ns}.jpg"
        os.link(src / "raw_data" / rel, d / "images" / image)
        frames.append(
            capture.CaptureFrame(
                t_ns=t_ns,
                T_A_Cgl=fr.to_row_major(fr.gl_from_cv(poses[t_us])),
                tracking=capture.TrackingState.TRACKING,
                image_intrinsics=k,
                texture_intrinsics=k,
                image=image,
            )
        )
    if not frames:
        raise ValueError(f"{src}: no image has a pose")
    frames.sort(key=lambda f: f.t_ns)
    ((w, h),) = sizes
    dt = np.median(np.diff([f.t_ns for f in frames])) / 1e9
    fps = max(1, round(1.0 / dt))
    t0 = datetime.fromtimestamp(0, UTC)
    meta = capture.CaptureSession(
        schema_version=capture.CAPTURE_SCHEMA_VERSION,
        session_id=session_id,
        kind=capture.SessionKind.TEST,
        building=building,
        start_floor=start_floor,
        device=capture.CaptureDevice(
            manufacturer="apple",
            model="iphone (LaMAR)",
            android_release="n/a",
            sdk_int=1,
            build_id="lamar",
            soc="unknown",
        ),
        arcore_sdk="n/a (ARKit)",
        arcore_apk="n/a (ARKit)",
        app_version=f"lamar:{name}",
        camera=capture.CaptureCamera(
            cpu_image=capture.Size(width=w, height=h),
            texture=capture.Size(width=w, height=h),
            fps_min=fps,
            fps_max=fps,
        ),
        path=capture.CapturePath.JPEG,
        image_every_frames=1,
        jpeg_quality=90,
        depth=False,
        depth_every_frames=1,
        imu_rate_hz=100,
        clock_period_s=3600.0,
        started_at=t0,
        ended_at=t0,
        operator="LaMAR",
    )
    (d / "session.json").write_text(meta.model_dump_json(indent=2), encoding="utf-8")
    (d / "frames.jsonl").write_text(
        "\n".join(f.model_dump_json() for f in frames) + "\n", encoding="utf-8"
    )
    (d / "annotations.jsonl").write_text("", encoding="utf-8")
    first = frames[0].t_ns
    (d / "clock.jsonl").write_text(
        json.dumps({"boot_ns": first, "mono_ns": first, "arcore_ns": first}) + "\n",
        encoding="utf-8",
    )
    _imu(src, d)
    return d


def _imu(src: Path, d: Path) -> None:
    """Gyroscope (rad/s) and magnetometer (uT) as they are; the accelerometer
    from iOS's gravity and user acceleration (in g) into Android's convention,
    which reads +9.81 m/s^2 upward at rest. Both platforms share the device
    axes in the natural (portrait) orientation."""
    rows = ["sensor,t_boot_ns,x,y,z"]
    for r in _rows(src / "fused_imu.txt"):
        t = int(r[0]) * US
        a = np.array([float(x) for x in r[1:4]])
        g = np.array([float(x) for x in r[10:13]])
        acc = -(a + g) * G
        rows.append(f"A,{t},{acc[0]:.5f},{acc[1]:.5f},{acc[2]:.5f}")
    for r in _rows(src / "gyroscope.txt"):
        rows.append(f"G,{int(r[0]) * US},{r[1]},{r[2]},{r[3]}")
    for r in _rows(src / "magnetometer.txt"):
        rows.append(f"M,{int(r[0]) * US},{r[1]},{r[2]},{r[3]}")
    (d / "imu.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("src", type=Path, nargs="+")
    p.add_argument("dst_root", type=Path)
    p.add_argument("--floor", type=int, default=0)
    a = p.parse_args()
    for s in a.src:
        print(convert(s, a.dst_root, a.floor))


if __name__ == "__main__":
    main()
