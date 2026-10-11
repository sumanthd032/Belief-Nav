"""The need-class classifier that picks the Mondrian class (docs/06 §4 step 7).

A need that names a room is a named-place need. Any other need goes to the
class whose training centroid is closest to the embedding of the need and its
expansions. The classifier is fitted on the training split and then frozen,
so conformal calibration per predicted class stays valid.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from beliefnav_need.embed import Embedder

NAMED_PLACE = "named_place"


def _query(text: str, expansions: Sequence[str]) -> str:
    return ". ".join([text, *expansions])


class NeedClassifier:
    def __init__(self, embedder: Embedder):
        self.embedder = embedder
        self.classes: list[str] = []
        self.centroids: NDArray[np.float64] = np.zeros((0, 0))

    def fit(
        self,
        texts: Sequence[str],
        expansions: Sequence[Sequence[str]],
        classes: Sequence[str],
    ) -> NeedClassifier:
        x = self.embedder.embed(
            [_query(t, e) for t, e in zip(texts, expansions, strict=True)], "query"
        )
        labels = np.asarray(classes)
        self.classes = sorted(set(classes) - {NAMED_PLACE})
        rows = [x[labels == c].mean(axis=0) for c in self.classes]
        c = np.vstack(rows)
        self.centroids = c / np.linalg.norm(c, axis=1, keepdims=True)
        return self

    def predict(self, text: str, expansions: Sequence[str], names_a_room: bool) -> str:
        if names_a_room:
            return NAMED_PLACE
        q = self.embedder.embed([_query(text, expansions)], "query")[0]
        return self.classes[int(np.argmax(self.centroids @ q))]
