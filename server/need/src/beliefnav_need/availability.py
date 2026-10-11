"""Availability of a place at a context time (docs/07 §5.4, docs/06 §4 step 6).

``a_c`` is zero when the place is closed or timetabled, and otherwise its
prior, moved by recent verification outcomes: a "printer broken" report
decays back toward the prior with a half-life fitted on data.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.common import Schema


class Slot(Schema):
    """A timetabled period; ``day`` is ISO (1 = Monday), times are local HH:MM."""

    day: int
    start: str
    end: str
    activity: str


class Timetable(Schema):
    id: str
    slots: list[Slot]


def within_hours(node: m.SceneNode, t: datetime) -> bool:
    """Open at local time ``t``; a node without hours is always open."""
    hours = node.knowledge.hours
    if hours is None:
        return True
    day = t.isoweekday()
    hhmm = t.strftime("%H:%M")
    return any(day in h.days and h.open <= hhmm < h.close for h in hours)


def busy_slot(
    node: m.SceneNode, timetables: dict[str, Timetable], t: datetime
) -> Slot | None:
    """The timetable slot occupying the room at ``t``, if any."""
    tt = timetables.get(node.knowledge.timetable_id or "")
    if tt is None:
        return None
    day = t.isoweekday()
    hhmm = t.strftime("%H:%M")
    return next((s for s in tt.slots if s.day == day and s.start <= hhmm < s.end), None)


def is_available(
    node: m.SceneNode, timetables: dict[str, Timetable], t: datetime
) -> bool:
    """Open by its hours and, for timetabled rooms, free."""
    return within_hours(node, t) and busy_slot(node, timetables, t) is None


def decayed(prior: float, observed: float, hours: float, half_life_h: float) -> float:
    """``prior + (observed - prior) 2^(-hours / half_life)``.

    For a place that alternates between working and broken periods of
    exponential length, this is exactly the chance of working ``hours`` after
    a state was observed with probability ``observed``.
    """
    return prior + (observed - prior) * 0.5 ** (hours / half_life_h)


@dataclass(frozen=True)
class Verified:
    t: datetime
    p_working: float


class VerificationCache:
    """Latest verification outcome per place, decaying toward the prior."""

    def __init__(self, half_life_h: float):
        self.half_life_h = half_life_h
        self._last: dict[str, Verified] = {}

    def record(self, place_id: str, t: datetime, p_working: float) -> None:
        old = self._last.get(place_id)
        if old is None or old.t <= t:
            self._last[place_id] = Verified(t, p_working)

    def adjust(self, place_id: str, prior: float, t: datetime) -> float:
        v = self._last.get(place_id)
        if v is None or v.t > t:
            return prior
        hours = (t - v.t).total_seconds() / 3600.0
        return decayed(prior, v.p_working, hours, self.half_life_h)

    def clear(self) -> None:
        self._last.clear()


def availability(
    node: m.SceneNode,
    timetables: dict[str, Timetable],
    t: datetime,
    default_prior: float,
    cache: VerificationCache | None = None,
) -> float:
    """``a_c`` at local time ``t``."""
    if not is_available(node, timetables, t):
        return 0.0
    prior = node.knowledge.availability_prior
    prior = default_prior if prior is None else prior
    return prior if cache is None else cache.adjust(node.id, prior, t)


@dataclass(frozen=True)
class DecayObservation:
    """A state seen at one time and checked again ``hours`` later."""

    prior: float
    observed: float
    hours: float
    working_later: bool


# Half-lives searched by ``fit_half_life``, in hours (log-spaced).
HALF_LIFE_GRID_H = tuple(float(x) for x in np.geomspace(0.05, 72.0, 400))
# Probabilities are clipped away from 0 and 1 in the log-likelihood.
LOG_EPS = 1e-9


def fit_half_life(observations: Sequence[DecayObservation]) -> float:
    """Maximum-likelihood half-life over ``HALF_LIFE_GRID_H``."""
    prior = np.array([o.prior for o in observations])
    seen = np.array([o.observed for o in observations])
    hours = np.array([o.hours for o in observations])
    y = np.array([o.working_later for o in observations], dtype=np.float64)

    def loglik(h: float) -> float:
        p = np.clip(prior + (seen - prior) * 0.5 ** (hours / h), LOG_EPS, 1 - LOG_EPS)
        return float(np.sum(y * np.log(p) + (1 - y) * np.log(1 - p)))

    return max(HALF_LIFE_GRID_H, key=loglik)


def renewal_half_life(prior: float, mean_down_h: float) -> float:
    """Half-life for alternating up and down periods with these means."""
    mean_up = mean_down_h * prior / (1.0 - prior)
    return math.log(2.0) / (1.0 / mean_up + 1.0 / mean_down_h)
