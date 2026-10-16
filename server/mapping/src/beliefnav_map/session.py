"""Reading a capture session folder (the ``capture`` contracts, docs/08 §3).

Every file is parsed with the shared contract models, so the pipeline reads
exactly what the phone writes. Frames become arrays for the later stages;
the IMU file is only summarised here, because it can hold millions of rows.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.schemas import capture

IMU_SENSORS = {"A": "accel", "G": "gyro", "M": "mag"}


@dataclass
class ImuStats:
    count: dict[str, int] = field(default_factory=dict)
    first_ns: dict[str, int] = field(default_factory=dict)
    last_ns: dict[str, int] = field(default_factory=dict)

    def rate_hz(self, sensor: str) -> float:
        n = self.count.get(sensor, 0)
        if n < 2:
            return 0.0
        return (n - 1) / ((self.last_ns[sensor] - self.first_ns[sensor]) / 1e9)


@dataclass
class Session:
    path: Path
    meta: capture.CaptureSession
    t_ns: NDArray[np.int64]
    tracking: NDArray[np.bool_]
    failure: list[str | None]
    poses: NDArray[np.float64]  # T_A_Cgl, (N, 4, 4)
    image: list[str | None]
    depth: list[str | None]
    depth_t_ns: list[int | None]
    image_intrinsics: list[capture.Intrinsics]
    annotations: list[capture.Annotation]
    clock: list[capture.ClockSample]
    wifi_scans: int
    imu: ImuStats
    summary: capture.CaptureSummary | None
    files: set[str]

    @property
    def duration_s(self) -> float:
        return float(self.t_ns[-1] - self.t_ns[0]) / 1e9 if len(self.t_ns) else 0.0


def _jsonl(path: Path, model):
    if not path.exists():
        return []
    return [
        model.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _imu(path: Path) -> ImuStats:
    stats = ImuStats()
    if not path.exists():
        return stats
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            s, t = row["sensor"], int(row["t_boot_ns"])
            if s not in stats.count:
                stats.count[s], stats.first_ns[s] = 0, t
            stats.count[s] += 1
            stats.last_ns[s] = t
    return stats


def load(path: Path | str) -> Session:
    d = Path(path).expanduser()
    meta = capture.CaptureSession.model_validate_json(
        (d / "session.json").read_text(encoding="utf-8")
    )
    frames = _jsonl(d / "frames.jsonl", capture.CaptureFrame)
    summary_path = d / "summary.json"
    summary = (
        capture.CaptureSummary.model_validate_json(summary_path.read_text())
        if summary_path.exists()
        else None
    )
    wifi = d / "wifi.jsonl"
    files = {str(p.relative_to(d)) for p in d.rglob("*") if p.is_file()}
    return Session(
        path=d,
        meta=meta,
        t_ns=np.array([f.t_ns for f in frames], dtype=np.int64),
        tracking=np.array(
            [f.tracking == capture.TrackingState.TRACKING for f in frames], dtype=bool
        ),
        failure=[f.failure for f in frames],
        poses=np.array([np.asarray(f.T_A_Cgl).reshape(4, 4) for f in frames])
        if frames
        else np.zeros((0, 4, 4)),
        image=[f.image for f in frames],
        depth=[f.depth for f in frames],
        depth_t_ns=[f.depth_t_ns for f in frames],
        image_intrinsics=[f.image_intrinsics for f in frames],
        annotations=_jsonl(d / "annotations.jsonl", capture.Annotation),
        clock=_jsonl(d / "clock.jsonl", capture.ClockSample),
        wifi_scans=sum(1 for line in wifi.read_text().splitlines() if line.strip())
        if wifi.exists()
        else 0,
        imu=_imu(d / "imu.csv"),
        summary=summary,
        files=files,
    )


def floor_labels(s: Session) -> list[int | None]:
    """The floor of every frame from the operator's taps (docs/08 §2 item 5).

    A session starts on its ``start_floor``. A FLOOR tap sets the floor from
    its time on. Between a STAIRS_END tap and the next FLOOR tap the floor is
    unknown, because the operator has not yet confirmed where the stairs led.
    """
    events = sorted(
        (a for a in s.annotations if a.kind in (
            capture.AnnotationKind.FLOOR, capture.AnnotationKind.STAIRS_END
        )),
        key=lambda a: a.t_ns,
    )  # fmt: skip
    out: list[int | None] = []
    floor: int | None = s.meta.start_floor
    k = 0
    for t in s.t_ns:
        while k < len(events) and events[k].t_ns <= t:
            e = events[k]
            floor = e.floor if e.kind == capture.AnnotationKind.FLOOR else None
            k += 1
        out.append(floor)
    return out


def dump(obj) -> str:
    return json.dumps(obj, indent=2, default=str)


def wifi(path: Path | str) -> list[tuple[int, dict[str, float]]]:
    """The session's Wi-Fi scans: (boot-clock time, BSSID to RSSI in dBm).
    ARCore frame times use the same clock (D-0071)."""
    f = Path(path).expanduser() / "wifi.jsonl"
    out = []
    for scan in _jsonl(f, capture.WifiScan):
        out.append((scan.t_boot_ns, {r.bssid: float(r.rssi) for r in scan.results}))
    return out
