"""Online API models: phone to server (docs/06 §2.2, §2.5, §2.6, §2.6b;
ARCHITECTURE §7.1).

Images travel as multipart JPEG next to the ``*Meta`` JSON part.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from beliefnav_core.config import FeedbackConfig, LocalizationConfig, NeedConfig
from beliefnav_core.schemas.common import (
    Box,
    Id,
    MapVersion,
    Mat4,
    Mat6,
    NonNegative,
    Probability,
    Schema,
    Vec3,
)

# Localization


class Priority(StrEnum):
    NORMAL = "NORMAL"
    ACTIVE = "ACTIVE"
    COLD = "COLD"


class Intrinsics(Schema):
    """Pinhole intrinsics rescaled to the sent image size."""

    fx: float
    fy: float
    cx: float
    cy: float
    w: Annotated[int, Field(gt=0)]
    h: Annotated[int, Field(gt=0)]


class OcrString(Schema):
    text: str
    conf: Probability
    box: Box


class WifiObservation(Schema):
    bssid_hash: Id
    rssi: float
    freq: Annotated[int, Field(gt=0, description="MHz")]
    age_ms: Annotated[int, Field(ge=0)]


class LocalizePrior(Schema):
    floors: list[int] = []
    places: list[str] = []


class LocalizeMeta(Schema):
    """JSON part of ``POST /v1/localize``."""

    map_version: MapVersion
    device_id: Id
    request_id: UUID
    priority: Priority
    t_ns: int = Field(description="ARCore frame timestamp of the sent image")
    intrinsics: Intrinsics
    T_A_Cgl: Mat4 = Field(description="ARCore camera pose at t_ns")
    gravity_Cgl: Vec3 = Field(description="unit gravity in the C_gl camera frame")
    ocr: list[OcrString] = []
    wifi: list[WifiObservation] | None = None
    prior: LocalizePrior | None = None
    previous_request_id: UUID | None = None


class LocalizeLatency(Schema):
    retrieval: NonNegative
    matching: NonNegative
    pnp: NonNegative
    total: NonNegative


class LocalizeHypothesis(Schema):
    T_M_Ccv: Mat4 = Field(description="camera pose in the map, T_{M<-C_cv}")
    cov6: Mat6 = Field(
        description="covariance of (x, y, z, rx, ry, rz): camera position in M and a "
        "small rotation of the camera about the M axes, row by row"
    )
    floor: int
    place_node: Id
    inliers: Annotated[int, Field(ge=0)]
    inlier_ratio: Probability
    retrieval_sim: float
    alias_margin: float
    reproj_px: NonNegative
    p_correct: Probability


class EmptyReason(StrEnum):
    LOW_TEXTURE = "LOW_TEXTURE"
    NO_OVERLAP = "NO_OVERLAP"


class FixCalibrator(Schema):
    """The calibrator behind every ``p_correct`` of a response (D-0158): the
    phone compares ``p_correct`` with this base rate (docs/07 §3.3)."""

    p_correct_version: str
    prior_correct: float = Field(gt=0.0, lt=1.0)


class LocalizeResponse(Schema):
    request_id: UUID
    map_version: MapVersion
    latency_ms: LocalizeLatency
    calibrator: FixCalibrator | None = Field(
        default=None, description="absent when p_correct is the uncalibrated prior"
    )
    hypotheses: Annotated[
        list[LocalizeHypothesis],
        Field(max_length=LocalizationConfig().max_hypotheses),
    ]
    reason: EmptyReason | None = None

    @model_validator(mode="after")
    def _sorted_and_explained(self) -> LocalizeResponse:
        p = [h.p_correct for h in self.hypotheses]
        if p != sorted(p, reverse=True):
            raise ValueError("hypotheses are sorted by p_correct, best first")
        if not self.hypotheses and self.reason is None:
            raise ValueError("an empty response gives a reason")
        return self


# Errors and health


class MapVersionConflict(Schema):
    """Body of an HTTP 409: the phone must download the current bundle."""

    error: Literal["map_version_mismatch"] = "map_version_mismatch"
    current_map_version: MapVersion


class HealthStatus(StrEnum):
    OK = "OK"
    DEGRADED = "DEGRADED"


class LocalizationHealth(Schema):
    """One map version known to the localization service (``/healthz``)."""

    building_id: str
    map_version: MapVersion
    current: bool
    loaded: bool
    calibrated: bool = Field(description="p_correct and covariance files exist")
    p_correct_version: str = Field(description="prior-v0 when not fitted")
    cov_inflation: float = Field(gt=0)
    calibrators_from: MapVersion | None = Field(
        default=None, description="version the calibrators were carried from"
    )


class HealthResponse(Schema):
    status: HealthStatus
    server_version: str
    map_versions: dict[str, MapVersion] = Field(description="building id to version")
    model_hashes: dict[str, str] = {}
    localization: list[LocalizationHealth] = []
    tunnel_url: str | None = Field(
        default=None,
        description="The quick tunnel's public address while it runs (D-0227);"
        " phones learn it on the campus path and use it off the campus Wi-Fi",
    )


class LocationCode(Schema):
    """``GET /v1/codes/{code}``: the building a location code points to
    (D-0185). The code is what a QR poster holds and a visitor types."""

    code: str = Field(pattern=r"^[A-Z0-9]{4,12}$")
    building_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_]{0,63}$")
    name: str = Field(min_length=1)


class BuildingInfo(Schema):
    """``GET /v1/buildings/{building_id}``: the current map of a building and
    its client bundle (docs/08 §9, S7.8)."""

    building_id: str
    map_version: MapVersion
    floors: list[int]
    bundle_bytes: int = Field(ge=0)
    bundle_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


# Needs


class NeedConstraints(Schema):
    step_free: bool = False
    avoid_stairs: bool = False


class BeliefPlace(Schema):
    """One belief component as the need service sees it: place and weight."""

    place_node: Id
    floor: int
    weight: Probability


class NeedRequest(Schema):
    request_id: UUID
    session_id: Id
    map_version: MapVersion
    text: Annotated[str, Field(min_length=1)]
    lang: Annotated[str, Field(pattern=r"^[a-z]{2}$")] = "en"
    time_local: AwareDatetime
    belief: list[BeliefPlace]
    constraints: NeedConstraints = Field(default_factory=NeedConstraints)
    alpha: Annotated[float, Field(gt=0.0, lt=1.0)] = NeedConfig().alpha
    clarification_answer: str | None = None
    tried: list[Id] = []
    """Places of this search already tried; the plan is solved over the rest
    (docs/07 §6.3)."""


class NeedStatus(StrEnum):
    OK = "OK"
    CLARIFY = "CLARIFY"
    EMPTY = "EMPTY"


class NeedCandidate(Schema):
    scene_node: Id
    name: str
    floor: int
    s_semantic: Probability
    a_avail: Probability
    p_satisfy: Probability
    explanation: str
    dist_m: NonNegative


class ConformalInfo(Schema):
    alpha: Annotated[float, Field(gt=0.0, lt=1.0)]
    qhat: float
    set: list[str]
    need_class: Id


class NeedPlan(Schema):
    order: list[str]
    expected_cost_m: NonNegative
    fallback: Id


class NeedResponse(Schema):
    request_id: UUID
    status: NeedStatus
    clarifying_question: str | None = None
    options: list[str] | None = None
    candidates: list[NeedCandidate] = []
    conformal: ConformalInfo | None = None
    plan: NeedPlan | None = None

    @model_validator(mode="after")
    def _fields_match_status(self) -> NeedResponse:
        # A named-place lookup is OK without a conformal set (docs/07 §5.3).
        if self.status is NeedStatus.OK and self.plan is None:
            raise ValueError("an OK response carries the plan")
        if self.status is NeedStatus.CLARIFY and not self.clarifying_question:
            raise ValueError("a CLARIFY response carries a question")
        return self


# Verification


class QuestionTemplate(StrEnum):
    OPEN = "OPEN"
    PRESENT = "PRESENT"
    WORKING = "WORKING"
    FREE_SEAT = "FREE_SEAT"


class VerifyMeta(Schema):
    """JSON part of ``POST /v1/verify``."""

    request_id: UUID
    map_version: MapVersion
    scene_node: Id
    question_template: QuestionTemplate
    ocr: list[OcrString] = []
    prior: Probability | None = None
    """The place's ``p_satisfy`` in the plan being followed; the server turns
    it into the posterior and the next step (docs/07 §6.3)."""


class VerifyAnswer(StrEnum):
    YES = "YES"
    NO = "NO"
    UNSURE = "UNSURE"


class VerifyNext(StrEnum):
    """What the phone does after a check (docs/07 §6.3)."""

    ARRIVED = "ARRIVED"
    """The place looks right; the person confirms with "Works" or "Does not work"."""
    ASK = "ASK"
    """Real doubt: the person is asked with one tap."""
    NEXT = "NEXT"
    """The place fails; the plan goes on from here."""


class VerifyResponse(Schema):
    request_id: UUID
    p_yes: Probability
    answer: VerifyAnswer
    evidence: str
    next: VerifyNext
    p_after: Probability | None = None
    """``P(the place satisfies | answer)`` from the request's prior."""


# Feedback


class FeedbackKind(StrEnum):
    ARRIVAL = "ARRIVAL"
    """The answer at a place of a need's plan: "Works" or "Does not work"."""
    SURVEY = "SURVEY"
    """Ratings and a suggestion after guidance, given with consent."""


class ArrivalAnswer(StrEnum):
    WORKS = "WORKS"
    DOES_NOT_WORK = "DOES_NOT_WORK"


class BuildingChange(StrEnum):
    """An answer to "Was anything different from the app?"; none is "No"."""

    PLACE_MOVED_OR_CLOSED = "PLACE_MOVED_OR_CLOSED"
    PATH_BLOCKED = "PATH_BLOCKED"
    NAME_OR_SIGN_WRONG = "NAME_OR_SIGN_WRONG"


Rating = Annotated[int, Field(ge=1, le=5)]
Suggestion = Annotated[
    str, Field(min_length=1, max_length=FeedbackConfig().suggestion_max_chars)
]


class FeedbackRequest(Schema):
    """``POST /v1/feedback`` (S14.8, D-0221): an arrival answer or a survey.
    It carries no device identifier, and the server keeps only the day."""

    request_id: UUID
    map_version: MapVersion
    kind: FeedbackKind
    place: Id | None = Field(
        default=None,
        description="scene node: the place answered (ARRIVAL) or the destination",
    )
    question_template: QuestionTemplate | None = None
    answer: ArrivalAnswer | None = None
    consent: bool = False
    ease_rating: Rating | None = Field(
        default=None, description="How easy was it to find your way?"
    )
    directions_rating: Rating | None = Field(
        default=None, description="How clear were the directions?"
    )
    changes: list[BuildingChange] | None = Field(
        default=None,
        description="Was anything different from the app? An empty list is No",
    )
    suggestion: Suggestion | None = None

    @model_validator(mode="after")
    def _fields_match_kind(self) -> FeedbackRequest:
        if self.changes is not None and len(set(self.changes)) != len(self.changes):
            raise ValueError("each change is named once")
        survey = (
            self.ease_rating,
            self.directions_rating,
            self.changes,
            self.suggestion,
        )
        if self.kind is FeedbackKind.ARRIVAL:
            if self.place is None or self.answer is None:
                raise ValueError("an arrival answer names the place and the answer")
            if any(v is not None for v in survey):
                raise ValueError("an arrival answer carries no survey fields")
            return self
        if not self.consent:
            raise ValueError("a survey is sent only with consent")
        if self.answer is not None or self.question_template is not None:
            raise ValueError("a survey carries no arrival answer")
        if all(v is None for v in survey):
            raise ValueError("a survey answers at least one question")
        return self
