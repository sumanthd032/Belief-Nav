"""Pose and belief models (docs/06 §2.1)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from beliefnav_core.config import MixtureConfig
from beliefnav_core.schemas.common import Id, NonNegative, Probability, Schema


class Pose4(Schema):
    """4-DoF ``T_{M<-A}``: translation in metres and yaw in radians."""

    tx: float
    ty: float
    tz: float
    yaw: float


class Gaussian4(Schema):
    mean: Pose4
    cov: Annotated[
        list[float],
        Field(min_length=16, max_length=16, description="4x4 covariance, row by row"),
    ]


class HypothesisSource(StrEnum):
    SERVER = "SERVER"
    LIFT_REINIT = "LIFT_REINIT"
    USER_TAP = "USER_TAP"


class IntegrityFlag(StrEnum):
    OK = "OK"
    AMBIGUOUS = "AMBIGUOUS"
    DEGRADED = "DEGRADED"
    LOST = "LOST"


class Hypothesis(Schema):
    id: Annotated[int, Field(ge=0)]
    comp: Gaussian4
    weight: Probability
    floor: int
    place_node: Id
    born_ts: int
    last_support_ts: int
    source: HypothesisSource


class BeliefSummary(Schema):
    hypotheses: Annotated[
        list[Hypothesis], Field(max_length=MixtureConfig().max_hypotheses)
    ]
    entropy_bits: NonNegative
    committed: bool
    committed_id: int | None = None
    integrity_flag: IntegrityFlag
    horizontal_error_m: NonNegative | None = Field(
        default=None,
        description="protection level (docs/09 §3.6): semi-major axis of the "
        "camera's 95% horizontal error ellipse under the committed hypothesis, "
        "else the heaviest one; null without a pose",
    )

    @model_validator(mode="after")
    def _committed_id_present(self) -> BeliefSummary:
        ids = {h.id for h in self.hypotheses}
        if self.committed and self.committed_id not in ids:
            raise ValueError("a committed belief names one of its hypotheses")
        if not self.committed and self.committed_id is not None:
            raise ValueError("committed_id is set only when committed")
        return self
