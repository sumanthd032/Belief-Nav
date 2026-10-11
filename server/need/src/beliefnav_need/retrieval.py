"""Recall stage (docs/07 §5.2 step 2, docs/06 §4 step 3).

Similarity of a card is the best cosine between its text and any of the
need's query texts (the need plus its expansions). The top N cards are kept,
together with every card whose name or alias the need mentions (mandatory
recall), so "take me to CR 504" always reaches CR 504 whatever the
embedding says.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.config import NeedConfig
from beliefnav_need.cards import PlaceCard
from beliefnav_need.embed import Embedder
from beliefnav_need.text import code


@dataclass(frozen=True)
class Retrieved:
    index: NDArray[np.int64]
    """Card indices, most similar first; named cards are always included."""
    similarity: NDArray[np.float64]
    named: frozenset[int]


def _fuzzy_in(name: str, text: str, threshold: float) -> bool:
    """Does a window of ``text`` as long as ``name`` match it closely?"""
    k = len(name)
    if k > len(text):
        return False
    for i in range(len(text) - k + 1):
        window = text[i : i + k]
        if window[0] != name[0]:
            continue
        sm = SequenceMatcher(None, window, name, autojunk=False)
        if sm.quick_ratio() >= threshold and sm.ratio() >= threshold:
            return True
    return False


class Retriever:
    def __init__(
        self,
        places: Sequence[PlaceCard],
        embedder: Embedder,
        cfg: NeedConfig | None = None,
    ):
        self.cfg = cfg or NeedConfig()
        self.places = list(places)
        self.embedder = embedder
        self.matrix = embedder.embed([p.text() for p in self.places], "passage")
        self._names = [
            (i, c)
            for i, p in enumerate(self.places)
            for c in {code(n) for n in (p.label, *p.aliases)}
            if len(c) >= self.cfg.named_min_chars
        ]

    def similarity(self, need: str, expansions: Sequence[str]) -> NDArray[np.float64]:
        q = self.embedder.embed([need, *expansions], "query")
        return (q @ self.matrix.T).max(axis=0)

    def named(self, need: str) -> frozenset[int]:
        text = code(need)
        th = self.cfg.named_min_similarity
        return frozenset(
            i for i, c in self._names if c in text or _fuzzy_in(c, text, th)
        )

    def retrieve(self, need: str, expansions: Sequence[str]) -> Retrieved:
        sim = self.similarity(need, expansions)
        order = np.argsort(-sim, kind="stable")
        top = order[: self.cfg.recall_top_n]
        named = self.named(need)
        extra = sorted(named - set(top.tolist()), key=lambda i: -sim[i])
        index = np.concatenate([top, np.asarray(extra, dtype=np.int64)]).astype(
            np.int64
        )
        return Retrieved(index=index, similarity=sim[index], named=named)
