"""Availability of a place at a context time (docs/07 §5.4, docs/06 §4 step 7)."""

from __future__ import annotations

from datetime import datetime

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


def availability(
    node: m.SceneNode,
    timetables: dict[str, Timetable],
    t: datetime,
    default_prior: float,
) -> float:
    """``a_c``: zero when closed or timetabled, otherwise the place's prior."""
    if not is_available(node, timetables, t):
        return 0.0
    prior = node.knowledge.availability_prior
    return default_prior if prior is None else prior
