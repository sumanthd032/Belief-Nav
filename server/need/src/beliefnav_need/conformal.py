"""Mondrian split-conformal sets with the any-of score (docs/07 §5.3, §5.3b).

The nonconformity of a calibration need is one minus the score of its best
satisfying candidate. Thresholds use the PAC quantile per need class; a class
with fewer than ``min_calibration_per_class`` needs uses the pooled threshold.
The same code serves the cost-aware family ``s_lambda = p - lambda d / d_ref``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from beliefnav_core.calibration import pac_conformal_quantile


def nonconformity(scores: ArrayLike, satisfies: ArrayLike) -> float:
    """``1 - max`` score over satisfying candidates; infinite when none."""
    s = np.asarray(scores, dtype=np.float64)
    mask = np.asarray(satisfies, dtype=bool)
    if not mask.any():
        return math.inf
    return float(1.0 - s[mask].max())


def cost_scores(
    p: ArrayLike, distance_m: ArrayLike, lam: float, distance_ref_m: float
) -> NDArray[np.float64]:
    """The cost-aware score family of §5.3b."""
    d = np.asarray(distance_m, dtype=np.float64)
    return np.asarray(p, dtype=np.float64) - lam * d / distance_ref_m


def conformal_set(scores: ArrayLike, qhat: float) -> NDArray[np.int64]:
    """Indices of the candidates in the set, best score first."""
    s = np.asarray(scores, dtype=np.float64)
    idx = np.flatnonzero(1.0 - s <= qhat)
    return idx[np.argsort(-s[idx], kind="stable")]


@dataclass(frozen=True)
class MondrianThresholds:
    alpha: float
    delta: float
    qhat: dict[str, float]
    n: dict[str, int]
    pooled: float
    pooled_classes: tuple[str, ...] = field(default=())

    def threshold(self, need_class: str) -> float:
        return self.qhat.get(need_class, self.pooled)

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha": self.alpha,
            "delta": self.delta,
            "qhat": self.qhat,
            "n": self.n,
            "pooled": self.pooled,
            "pooled_classes": list(self.pooled_classes),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MondrianThresholds:
        return cls(
            float(d["alpha"]),
            float(d["delta"]),
            {k: float(v) for k, v in d["qhat"].items()},
            {k: int(v) for k, v in d["n"].items()},
            float(d["pooled"]),
            tuple(d["pooled_classes"]),
        )


def fit_mondrian(
    r: ArrayLike,
    classes: Sequence[str],
    alpha: float,
    delta: float,
    min_per_class: int,
) -> MondrianThresholds:
    scores = np.asarray(r, dtype=np.float64)
    labels = np.asarray(classes)
    pooled = pac_conformal_quantile(scores, alpha, delta)
    qhat: dict[str, float] = {}
    n: dict[str, int] = {}
    small = []
    for c in sorted(set(labels.tolist())):
        sc = scores[labels == c]
        n[c] = len(sc)
        if len(sc) >= min_per_class:
            qhat[c] = pac_conformal_quantile(sc, alpha, delta)
        else:
            small.append(c)
    return MondrianThresholds(alpha, delta, qhat, n, pooled, tuple(small))
