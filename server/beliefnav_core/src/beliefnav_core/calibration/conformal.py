"""Conformal quantiles (docs/07 §5.3).

Scores are nonconformity scores: smaller means more conforming. A test point
is covered when its score is at most the returned threshold.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike
from scipy import stats


def _kth_smallest(scores: ArrayLike, k: int) -> float:
    s = np.sort(np.asarray(scores, dtype=np.float64))
    if k > len(s):
        return math.inf
    return float(s[k - 1])


def split_conformal_rank(n: int, alpha: float) -> int:
    """Rank ``ceil((n + 1)(1 - alpha))`` of the marginal split-conformal quantile."""
    return math.ceil((n + 1) * (1.0 - alpha))


def split_conformal_quantile(scores: ArrayLike, alpha: float) -> float:
    """Marginal guarantee: coverage at least 1 - alpha on average over draws."""
    n = len(np.asarray(scores))
    return _kth_smallest(scores, split_conformal_rank(n, alpha))


def pac_conformal_rank(n: int, alpha: float, delta: float) -> int:
    """Rank ``Binom^-1(1 - delta; n, 1 - alpha) + 1`` of the PAC quantile.

    With the k-th smallest of n continuous scores as threshold, the coverage
    is Beta(k, n + 1 - k), so P(coverage >= 1 - alpha) equals
    P(Binom(n, 1 - alpha) <= k - 1), which this k makes at least 1 - delta.
    """
    return int(stats.binom.ppf(1.0 - delta, n, 1.0 - alpha)) + 1


def pac_conformal_quantile(scores: ArrayLike, alpha: float, delta: float) -> float:
    """Training-conditional guarantee: coverage at least 1 - alpha with
    probability at least 1 - delta over the calibration draw."""
    n = len(np.asarray(scores))
    return _kth_smallest(scores, pac_conformal_rank(n, alpha, delta))
