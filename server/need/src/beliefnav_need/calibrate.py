"""Score fusion and calibration (docs/07 §5.2 step 4 and §9).

``s̃ = sigmoid(w . z + b)`` over features of a (need, place) pair: the model's
log-odds, the retrieval similarity, the affordance overlap between the
expansions and the place, and the name share (``1/k`` when the need names
this place and ``k - 1`` others with the same name, else 0). Pairs found by
name and pairs found by meaning are different processes, so each gets its
own logistic model. The label is "the place is of a kind that satisfies the
need"; time enters through ``a_c`` (D-0053). Fitted on the training split only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from beliefnav_core.calibration import LogisticCalibrator
from beliefnav_need.cards import PlaceCard
from beliefnav_need.text import terms

# Model probabilities are clipped to [EPS, 1 - EPS] before taking log-odds.
EPS = 1e-6
FEATURES = ("model_logit", "similarity", "overlap", "name_share")
# Columns used by the model for pairs found by name and for the others.
NAMED_COLUMNS = (0, 1, 3)
OTHER_COLUMNS = (0, 1, 2)


def overlap(expansions: Sequence[str], place: PlaceCard) -> float:
    """Share of the expansion terms that the place's affordances mention."""
    need_terms = {t for e in expansions for t in terms(e)}
    if not need_terms:
        return 0.0
    place_terms = {t for a in (*place.affordances, *place.services) for t in terms(a)}
    return len(need_terms & place_terms) / len(need_terms)


def features(
    s: ArrayLike, sim: ArrayLike, ov: ArrayLike, name_share: ArrayLike
) -> NDArray[np.float64]:
    p = np.clip(np.asarray(s, dtype=np.float64), EPS, 1.0 - EPS)
    return np.column_stack(
        [np.log(p / (1.0 - p)), sim, ov, np.asarray(name_share, dtype=np.float64)]
    )


@dataclass(frozen=True)
class ScoreCalibrator:
    other: LogisticCalibrator
    named: LogisticCalibrator | None

    @classmethod
    def fit(cls, x: ArrayLike, y: ArrayLike) -> ScoreCalibrator:
        xs = np.asarray(x, dtype=np.float64)
        ys = np.asarray(y, dtype=np.float64)
        by_name = xs[:, 3] > 0.0
        named = None
        if by_name.any() and 0.0 < ys[by_name].mean() < 1.0:
            named = LogisticCalibrator.fit(xs[by_name][:, NAMED_COLUMNS], ys[by_name])
        other = LogisticCalibrator.fit(xs[~by_name][:, OTHER_COLUMNS], ys[~by_name])
        return cls(other, named)

    def predict(self, x: ArrayLike) -> NDArray[np.float64]:
        xs = np.asarray(x, dtype=np.float64)
        out = self.other.predict(xs[:, OTHER_COLUMNS])
        by_name = xs[:, 3] > 0.0
        if self.named is not None and by_name.any():
            out[by_name] = self.named.predict(xs[by_name][:, NAMED_COLUMNS])
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "features": list(FEATURES),
            "other": {"columns": list(OTHER_COLUMNS), "model": self.other.to_dict()},
            "named": None
            if self.named is None
            else {"columns": list(NAMED_COLUMNS), "model": self.named.to_dict()},
        }
