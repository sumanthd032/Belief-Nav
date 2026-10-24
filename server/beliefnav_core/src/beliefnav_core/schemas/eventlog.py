"""Event logs for replay (ARCHITECTURE §7.4).

An event log is a JSON-lines file: one event per line, the first one a
``session_start``, ``t_ns`` in the ARCore time base and never decreasing. The
app (study mode), the simulator and the replay runner all use this format.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from itertools import pairwise
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field, RootModel, TypeAdapter

from beliefnav_core.schemas.api import (
    LocalizeResponse,
    NeedRequest,
    NeedResponse,
    OcrString,
    Priority,
    VerifyMeta,
    VerifyResponse,
    WifiObservation,
)
from beliefnav_core.schemas.belief import BeliefSummary, Pose4
from beliefnav_core.schemas.common import Id, MapVersion, Mat4, Schema, SchemaVersion


class EventBase(Schema):
    t_ns: int = Field(description="ARCore time base")


class SessionMode(StrEnum):
    USER = "USER"
    CAPTURE = "CAPTURE"
    STUDY = "STUDY"
    SIMULATION = "SIMULATION"


class SessionStart(EventBase):
    type: Literal["session_start"] = "session_start"
    schema_version: SchemaVersion
    session_id: Id
    mode: SessionMode
    device: Id
    app_version: Id
    map_version: MapVersion | None = None
    config_hashes: dict[str, str] = {}
    configs: dict[str, dict[str, Any]] | None = None


class ClockPairEvent(EventBase):
    type: Literal["clock_pair"] = "clock_pair"
    boot_ns: int = Field(description="SystemClock.elapsedRealtimeNanos()")
    mono_ns: int = Field(description="System.nanoTime()")


class TrackingState(StrEnum):
    TRACKING = "TRACKING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"


class ArPose(EventBase):
    type: Literal["ar_pose"] = "ar_pose"
    T_A_Cgl: Mat4
    tracking: TrackingState


class TrackingChange(EventBase):
    type: Literal["tracking_change"] = "tracking_change"
    state: TrackingState
    failure_reason: str | None = None


class LocalizeSent(EventBase):
    type: Literal["localize_sent"] = "localize_sent"
    request_id: UUID
    priority: Priority
    frame_t_ns: int
    T_A_Cgl: Mat4 = Field(description="ARCore pose of the sent frame")
    high_res: bool = False


class LocalizeResult(EventBase):
    type: Literal["localize_result"] = "localize_result"
    request_id: UUID
    http_status: int
    rtt_ms: Annotated[float, Field(ge=0.0)]
    response: LocalizeResponse | None = None
    error: str | None = None


class OcrResult(EventBase):
    type: Literal["ocr"] = "ocr"
    frame_t_ns: int
    high_res: bool = False
    strings: list[OcrString]


class WifiScan(EventBase):
    type: Literal["wifi_scan"] = "wifi_scan"
    observations: list[WifiObservation]


class MotionKind(StrEnum):
    STAIRS = "STAIRS"
    LIFT = "LIFT"


class MotionEvent(EventBase):
    type: Literal["motion"] = "motion"
    kind: MotionKind
    start_t_ns: int
    end_t_ns: int
    dy_m: float


class UserActionKind(StrEnum):
    FLOOR_ANSWER = "FLOOR_ANSWER"
    PROMPT_ALIGNED = "PROMPT_ALIGNED"
    PROMPT_DISMISSED = "PROMPT_DISMISSED"
    DESTINATION_SELECTED = "DESTINATION_SELECTED"
    NEED_SUBMITTED = "NEED_SUBMITTED"
    CLARIFICATION_ANSWERED = "CLARIFICATION_ANSWERED"
    ARRIVAL_CONFIRMED = "ARRIVAL_CONFIRMED"
    ARRIVAL_REJECTED = "ARRIVAL_REJECTED"
    CANCELLED = "CANCELLED"


class UserAction(EventBase):
    type: Literal["user_action"] = "user_action"
    action: UserActionKind
    value: str | None = None


class NeedPlanEvent(EventBase):
    type: Literal["need_plan"] = "need_plan"
    request: NeedRequest
    response: NeedResponse


class VerifyOutcome(EventBase):
    type: Literal["verify"] = "verify"
    request: VerifyMeta
    response: VerifyResponse


class BeliefUpdate(EventBase):
    """Belief after an update: written by the app and by the replay runner."""

    type: Literal["belief"] = "belief"
    summary: BeliefSummary


class DecisionAction(StrEnum):
    """Actions of the decision layer (docs/07 §8)."""

    INITIALIZE = "INITIALIZE"
    DISAMBIGUATE = "DISAMBIGUATE"
    ROBUST_GUIDE = "ROBUST_GUIDE"
    GUIDE = "GUIDE"
    VERIFY = "VERIFY"
    ASK = "ASK"
    ARRIVED = "ARRIVED"


class GuidanceState(StrEnum):
    """States of the guidance state machine (ARCHITECTURE.md §10)."""

    LOCATING = "LOCATING"
    AMBIGUOUS = "AMBIGUOUS"
    PROMPTING = "PROMPTING"
    ROBUST_GUIDE = "ROBUST_GUIDE"
    COMMITTED = "COMMITTED"
    REALIGNING = "REALIGNING"
    VERIFYING = "VERIFYING"
    ARRIVED = "ARRIVED"
    DEGRADED = "DEGRADED"


class PromptInfo(Schema):
    """A camera prompt: turn by ``yaw_offset_deg`` from the current heading."""

    yaw_offset_deg: float
    expected_ig_bits: Annotated[float, Field(ge=0.0)]
    cost_s: Annotated[float, Field(ge=0.0)]
    label: str | None = None


class PrefixStep(Schema):
    """Turn by ``turn_deg`` (positive is left), then walk ``distance_m``."""

    turn_deg: float
    distance_m: Annotated[float, Field(ge=0.0)]


class PrefixInfo(Schema):
    steps: list[PrefixStep]
    length_m: Annotated[float, Field(ge=0.0)]


class DecisionEvent(EventBase):
    """Output of the decision layer: written by the app and the replay runner."""

    type: Literal["decision"] = "decision"
    action: DecisionAction
    state: GuidanceState
    destination: Id | None = None
    prompt: PromptInfo | None = None
    prefix: PrefixInfo | None = None
    route_length_m: Annotated[float, Field(ge=0.0)] | None = None
    committed_floor: int | None = None
    render_T_M_A: Pose4 | None = Field(
        default=None,
        description="the rate-limited T_{M<-A} the guidance is drawn with "
        "(docs/07 §2.5), while committed",
    )
    floor_question: list[int] | None = Field(
        default=None,
        description="the one-tap floor question after a lift (docs/07 §3.4c): "
        "the floors offered, while it is open",
    )


class TruthSource(StrEnum):
    SIMULATED = "SIMULATED"
    SURVEYED = "SURVEYED"


class GroundTruth(EventBase):
    """True state, in simulated or surveyed sessions only."""

    type: Literal["ground_truth"] = "ground_truth"
    source: TruthSource
    floor: int
    place_node: Id | None = None
    T_M_A: Mat4 | None = None


class SessionEnd(EventBase):
    type: Literal["session_end"] = "session_end"
    reason: str


Event = Annotated[
    SessionStart
    | ClockPairEvent
    | ArPose
    | TrackingChange
    | LocalizeSent
    | LocalizeResult
    | OcrResult
    | WifiScan
    | MotionEvent
    | UserAction
    | NeedPlanEvent
    | VerifyOutcome
    | BeliefUpdate
    | DecisionEvent
    | GroundTruth
    | SessionEnd,
    Field(discriminator="type"),
]


class EventLine(RootModel[Event]):
    """One line of an event log."""


_EVENT = TypeAdapter(Event)


class EventLogError(ValueError):
    pass


def parse_event(line: str) -> Any:
    return _EVENT.validate_json(line)


def dump_event(event: Schema) -> str:
    return event.model_dump_json(exclude_none=True)


def check_events(events: list[Any]) -> None:
    if not events or not isinstance(events[0], SessionStart):
        raise EventLogError("an event log starts with session_start")
    for prev, cur in pairwise(events):
        if cur.t_ns < prev.t_ns:
            raise EventLogError(f"t_ns decreases at a {cur.type} event")


def read_event_log(path: Path) -> list[Any]:
    lines = path.read_text(encoding="utf-8").splitlines()
    events = [parse_event(line) for line in lines if line.strip()]
    check_events(events)
    return events


def write_event_log(path: Path, events: Iterable[Schema]) -> None:
    events = list(events)
    check_events(events)
    path.write_text("".join(dump_event(e) + "\n" for e in events), encoding="utf-8")
