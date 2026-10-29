"""Capture sessions: what the app's capture mode writes for mapping
(docs/08 §2 and §3).

A session is a folder ``session_<session_id>/`` holding:

- ``session.json``: ``CaptureSession``, written at the start and rewritten
  with ``ended_at`` when the session stops;
- ``frames.jsonl``: one ``CaptureFrame`` per ARCore camera frame (30 Hz);
- ``images/<t_ns>.jpg``: CPU-image JPEGs, every ``image_every_frames``-th
  frame and every frame an annotation marks (JPEG path);
- ``recording.mp4``: the ARCore recording with the ``frames`` data track
  (recording path);
- ``depth/<t_ns>.png`` (16-bit, millimetres), ``depth/<t_ns>_raw.png`` and
  ``depth/<t_ns>_conf.png`` (8-bit confidence), when depth is on, named by
  the frame that read them; the depth image's own time is the frame's
  ``depth_t_ns``;
- ``imu.csv``: ``sensor,t_boot_ns,x,y,z`` with sensor ``A`` (accelerometer,
  m/s^2), ``G`` (gyroscope, rad/s) or ``M`` (magnetometer, uT); times are
  ``SensorEvent.timestamp`` on the boot clock;
- ``wifi.jsonl``: one ``WifiScan`` per scan;
- ``annotations.jsonl``: one ``Annotation`` per operator tap;
- ``clock.jsonl``: one ``ClockSample`` at the start and every
  ``clock_period_s`` seconds;
- ``device.jsonl``: one ``DeviceSample`` (heat, battery, memory) every
  ``device_period_s`` seconds;
- ``summary.json``: ``CaptureSummary``, written when the session stops.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, Field

from beliefnav_core.schemas.api import Intrinsics, QuestionTemplate
from beliefnav_core.schemas.common import (
    Id,
    Mat4,
    NonNegative,
    Probability,
    Schema,
    SchemaVersion,
)

# Capture sessions are archived raw data, so their format has its own version,
# separate from the API and map contracts (SCHEMA_VERSION).
CAPTURE_SCHEMA_VERSION = "1.4.0"

PositiveInt = Annotated[int, Field(gt=0)]
Count = Annotated[int, Field(ge=0)]


class SessionKind(StrEnum):
    """The scanning protocol's session types (docs/08 §2)."""

    MAPPING = "MAPPING"
    HELD_OUT = "HELD_OUT"
    STAIR_BRIDGE = "STAIR_BRIDGE"
    LIFT_LOBBY = "LIFT_LOBBY"
    TEST = "TEST"


class CapturePath(StrEnum):
    """JPEG frames from the CPU image, or an ARCore MP4 recording (test T9)."""

    JPEG = "JPEG"
    RECORDING = "RECORDING"


class TrackingState(StrEnum):
    TRACKING = "TRACKING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"


class Size(Schema):
    width: PositiveInt
    height: PositiveInt


class CaptureDevice(Schema):
    manufacturer: str
    model: str
    android_release: str
    sdk_int: PositiveInt
    build_id: str
    soc: str


class CaptureCamera(Schema):
    """The ARCore camera mode the session ran with."""

    cpu_image: Size
    texture: Size
    fps_min: PositiveInt
    fps_max: PositiveInt


class CaptureSession(Schema):
    schema_version: SchemaVersion
    session_id: Id
    kind: SessionKind
    building: Id
    start_floor: int
    device: CaptureDevice
    arcore_sdk: str
    arcore_apk: str
    app_version: str
    camera: CaptureCamera
    path: CapturePath
    image_every_frames: PositiveInt
    jpeg_quality: Annotated[int, Field(ge=1, le=100)]
    depth: bool
    depth_every_frames: PositiveInt
    imu_rate_hz: PositiveInt
    clock_period_s: Annotated[float, Field(gt=0.0)]
    device_period_s: Annotated[float, Field(gt=0.0)] = 10.0
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    operator: str | None = None


class CaptureFrame(Schema):
    """One ARCore camera frame: pose ``T_{A<-C_gl}``, tracking and intrinsics."""

    t_ns: int
    T_A_Cgl: Mat4
    tracking: TrackingState
    failure: str | None = Field(
        default=None, description="TrackingFailureReason while not tracking"
    )
    image_intrinsics: Intrinsics
    texture_intrinsics: Intrinsics
    image: str | None = Field(default=None, description="images/ file name")
    depth: str | None = Field(default=None, description="depth/ file name stem")
    depth_t_ns: int | None = Field(
        default=None,
        description="Timestamp of the depth image itself. ARCore depth comes at "
        "a lower rate than the camera and can be older than the frame that read "
        "it, so depth pairs with the pose of this time (CONTRIBUTING.md rule 2)",
    )


class WifiResult(Schema):
    bssid: str
    ssid_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
    rssi: int
    freq_mhz: PositiveInt
    t_boot_ns: int


class WifiScan(Schema):
    """One Wi-Fi scan; ``t_boot_ns`` is when its results arrived (boot clock)."""

    t_boot_ns: int
    results: list[WifiResult]


class AnnotationKind(StrEnum):
    """Operator taps during a scan (docs/08 §2)."""

    FLOOR = "FLOOR"
    LIFT_DOOR = "LIFT_DOOR"
    STAIRS_START = "STAIRS_START"
    STAIRS_END = "STAIRS_END"
    ENTRANCE = "ENTRANCE"
    POI = "POI"
    VERIFY = "VERIFY"
    """A labelled verification frame (S12.5, D-0202): ``place``,
    ``question`` and ``answer`` say what the frame shows."""


class Annotation(Schema):
    """A tap, stamped with the ARCore frame it was made on."""

    t_ns: int
    kind: AnnotationKind
    floor: int | None = None
    note: str | None = None
    T_A_Cgl: Mat4 | None = None
    place: Id | None = None
    """The scene node a VERIFY frame shows."""
    question: QuestionTemplate | None = None
    answer: bool | None = None
    """The true answer to ``question`` for the place in this frame."""


class ClockSample(Schema):
    """``elapsedRealtimeNanos`` and ``nanoTime`` read back to back, with the
    latest ARCore frame timestamp when there is one (docs/06 §6.3)."""

    boot_ns: int
    mono_ns: int
    arcore_ns: int | None = None


class DeviceSample(Schema):
    """Heat, battery and memory of the phone (tests T1 and T10, docs/17 §6)."""

    t_boot_ns: int
    thermal_status: Annotated[
        int, Field(ge=-1, description="PowerManager.THERMAL_STATUS_*, -1 unknown")
    ]
    headroom: float | None = Field(
        default=None, description="Forecast thermal headroom; 1.0 means throttling"
    )
    battery_temp_c: float
    battery_pct: Annotated[int, Field(ge=0, le=100)]
    charging: bool
    app_pss_mb: NonNegative


class ImuRates(Schema):
    accel_hz: NonNegative
    gyro_hz: NonNegative
    mag_hz: NonNegative


class CaptureSummary(Schema):
    """Counts and checks computed on the phone when the session stops."""

    session_id: Id
    duration_s: NonNegative
    frames: Count
    dropped_frames: Annotated[
        Count, Field(description="Intervals over the drop factor times nominal")
    ]
    max_gap_ms: NonNegative
    monotonic: bool
    tracking_share: Probability
    tracking_losses: Count
    longest_loss_s: NonNegative
    images: Count
    skipped_images: Annotated[
        Count, Field(description="Images not saved because the encoder was behind")
    ]
    depth_frames: Count
    imu_samples: Count
    imu_rates: ImuRates
    wifi_scans: Count
    annotations: Count
    floors: list[int]
    clock_samples: Count
    max_thermal_status: Annotated[int, Field(ge=-1)] = -1
    gl_work_ms_p95: NonNegative = Field(
        default=0.0, description="The recorder's own work per frame on the GL thread"
    )
    gl_work_ms_max: NonNegative = 0.0
    bytes: Count
