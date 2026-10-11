"""One clarifying question when the set is too large (docs/07 §5.3b).

Candidate questions split the set by floor or by kind of place. The question
with the smallest expected set size after the answer is asked, where the
chance of each answer is its share of the members' satisfaction
probabilities. Answers beyond ``max_options`` are merged into one.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from beliefnav_need.cards import PlaceCard

OTHER = "Somewhere else"
# Room label prefixes and the words a person would answer with.
ROOM_KINDS = {"CR": "A classroom", "LAB": "A computer lab", "DR": "A faculty cabin"}


@dataclass(frozen=True)
class Question:
    text: str
    options: tuple[str, ...]
    groups: tuple[tuple[int, ...], ...]
    """Positions in the set for each option."""
    expected_size: float

    def answer(self, option: str) -> tuple[int, ...]:
        return self.groups[self.options.index(option)]


def kind_of(place: PlaceCard) -> str:
    if place.kind == "ROOM":
        head = place.label.split()[0].rstrip(".").upper()
        return ROOM_KINDS.get(head, place.label)
    return place.label


def _question(
    text: str,
    members: Sequence[PlaceCard],
    weights: np.ndarray,
    key: Callable[[PlaceCard], str],
    max_options: int,
) -> Question | None:
    groups: dict[str, list[int]] = {}
    for i, p in enumerate(members):
        groups.setdefault(key(p), []).append(i)
    if len(groups) < 2:
        return None
    total = float(weights.sum()) or 1.0
    ranked = sorted(groups.items(), key=lambda kv: -weights[kv[1]].sum())
    if len(ranked) > max_options:
        head = ranked[: max_options - 1]
        rest = [i for _, g in ranked[max_options - 1 :] for i in g]
        ranked = [*head, (OTHER, rest)]
    expected = sum(weights[g].sum() / total * len(g) for _, g in ranked)
    return Question(
        text=text,
        options=tuple(k for k, _ in ranked),
        groups=tuple(tuple(g) for _, g in ranked),
        expected_size=float(expected),
    )


def choose_question(
    members: Sequence[PlaceCard], weights: Sequence[float], max_options: int
) -> Question | None:
    w = np.asarray(weights, dtype=np.float64)
    candidates = [
        _question(
            "Which floor would suit you?",
            members,
            w,
            lambda p: f"Floor {p.floor}",
            max_options,
        ),
        _question(
            "What kind of place would you like?", members, w, kind_of, max_options
        ),
    ]
    found = [q for q in candidates if q is not None]
    return min(found, key=lambda q: q.expected_size) if found else None
