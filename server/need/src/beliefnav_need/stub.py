"""A deterministic stub backend for tests and simulation.

It stands in for the language model: a small hand-written lexicon maps cue
words to affordances (expansion), and the yes/no score is a logistic function
of affordance hits, word overlap and an exact name match, plus deterministic
noise. The lexicon is written independently of the synthetic templates and
has gaps on purpose ("someone fainted"), so the stub makes the kind of
mistakes the conformal layer has to absorb.
"""

from __future__ import annotations

import hashlib
import math
import struct
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.config.base import Config
from beliefnav_need.cards import PlaceCard
from beliefnav_need.model import TEMPLATE_VERSION, sigmoid
from beliefnav_need.text import code, terms, words

# Affordance phrase -> cues. A cue matches a word prefix, or a phrase when it
# contains a space.
LEXICON: dict[str, tuple[str, ...]] = {
    "drinking water": ("water", "thirst", "drink", "bottle", "cooler", "refill"),
    "washroom": ("washroom", "toilet", "restroom", "loo", "wash my hand", "lavator"),
    "seating": ("sit", "seat", "bench", "tired", "rest", "wait"),
    "print": ("print", "hard copy"),
    "photocopy": ("photocop", "xerox", "copy", "copies"),
    "submit forms": (
        "form",
        "submit",
        "signed",
        "application",
        "certificate",
        "bonafide",
        "leave letter",
        "department office",
    ),
    "free classroom": (
        "classroom",
        "empty class",
        "free class",
        "free room",
        "discussion",
    ),
    "computers": (
        "computer",
        "pc",
        "desktop",
        "system",
        "lab machine",
        "email",
        "my code",
    ),
    "first aid": (
        "first aid",
        "first-aid",
        "bandage",
        "cut",
        "hurt",
        "injur",
        "dizzy",
        "medical",
    ),
    "charging": ("charg", "battery", "socket", "plug", "outlet", "power"),
    "quiet": ("quiet", "calm", "silent", "concentrat", "peace", "noise", "study"),
    "exam schedule": (
        "exam",
        "notice",
        "timetable",
        "schedule",
        "circular",
        "internals",
    ),
}


class StubModelConfig(Config):
    """Logit weights and noise of the stub score."""

    intercept: float = -3.0
    affordance_hit: float = 4.5
    word_overlap: float = 2.5
    name_match: float = 7.0
    noise_sd: float = 0.9
    max_items: int = 8
    seed: int = 0


def _cue_hits(text: str, cue: str) -> bool:
    if " " in cue or "-" in cue:
        return cue in text.lower()
    return any(w.startswith(cue) for w in words(text))


def _gauss(*parts: str) -> float:
    """A standard normal draw fixed by the hashed inputs (Box-Muller)."""
    digest = hashlib.sha256("|".join(parts).encode()).digest()
    a, b = struct.unpack("<QQ", digest[:16])
    u1 = (a + 1) / 2.0**64
    u2 = b / 2.0**64
    return math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)


class StubModel:
    name = "stub"
    template_version = TEMPLATE_VERSION

    def __init__(self, cfg: StubModelConfig | None = None):
        self.cfg = cfg or StubModelConfig()

    def expand(self, need: str) -> list[str]:
        hits = [
            a for a, cues in LEXICON.items() if any(_cue_hits(need, c) for c in cues)
        ]
        return hits[: self.cfg.max_items]

    def score(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        return sigmoid(self.logodds(need, places))

    def logodds(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        c = self.cfg
        expanded = set(self.expand(need))
        need_terms = terms(need) | {t for a in expanded for t in terms(a)}
        need_code = code(need)
        out = np.empty(len(places))
        for i, p in enumerate(places):
            place_terms = terms(p.text())
            overlap = len(need_terms & place_terms) / max(1, len(need_terms))
            hit = bool(expanded & set(p.affordances))
            named = len(code(p.label)) >= 3 and code(p.label) in need_code
            logit = (
                c.intercept
                + c.affordance_hit * hit
                + c.word_overlap * overlap
                + c.name_match * named
                + c.noise_sd * _gauss(str(c.seed), need, p.id)
            )
            out[i] = logit
        return out
