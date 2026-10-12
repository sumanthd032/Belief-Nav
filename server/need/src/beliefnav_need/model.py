"""The need model interface and versioned prompt templates (docs/07 §5.2).

A backend does two things: expand a need into affordance phrases, and score
"could this place satisfy the need?" as P(Yes) from the log-probabilities of
the answers Yes and No. Opening hours and timetables are not in the prompt;
they enter through the availability term ``a_c`` (D-0053).
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import resources
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from beliefnav_need.cards import PlaceCard

TEMPLATE_VERSION = "v1"


@dataclass(frozen=True)
class PromptTemplate:
    """A chat prompt with ``### system`` and ``### user`` sections."""

    name: str
    version: str
    system: str
    user: str
    sha256: str

    @classmethod
    def load(cls, name: str, version: str = TEMPLATE_VERSION) -> PromptTemplate:
        raw = (
            resources.files("beliefnav_need")
            .joinpath(f"prompts/{name}-{version}.txt")
            .read_text(encoding="utf-8")
        )
        sections: dict[str, list[str]] = {}
        current = None
        for line in raw.splitlines():
            if line.startswith("### "):
                current = line[4:].strip()
                sections[current] = []
            elif current is not None:
                sections[current].append(line)
        return cls(
            name=name,
            version=version,
            system="\n".join(sections["system"]).strip(),
            user="\n".join(sections["user"]).strip(),
            sha256=hashlib.sha256(raw.encode()).hexdigest(),
        )

    def messages(self, **fields: object) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": self.system},
            {"role": "user", "content": self.user.format(**fields)},
        ]


class NeedModel(Protocol):
    """A model backend: the stub, a small CPU model, or vLLM on the server."""

    name: str
    template_version: str

    def expand(self, need: str) -> list[str]:
        """Up to ``max_items`` affordance phrases for the need."""
        ...

    def logodds(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        """log P(Yes) - log P(No) for each place, unclipped (D-0092)."""
        ...

    def score(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        """P(Yes) for each place: the sigmoid of ``logodds``."""
        ...


def sigmoid(x: NDArray[np.float64]) -> NDArray[np.float64]:
    """Logistic function, stable for large positive and negative inputs."""
    x = np.asarray(x, dtype=np.float64)
    out = np.empty_like(x)
    pos = x >= 0
    out[pos] = 1.0 / (1.0 + np.exp(-x[pos]))
    e = np.exp(x[~pos])
    out[~pos] = e / (1.0 + e)
    return out
