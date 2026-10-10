"""Confidence intervals for rates and statistics (docs/09)."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from numpy.typing import ArrayLike
from scipy import stats


def wilson_interval(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion k / n."""
    if n <= 0 or not 0 <= k <= n:
        raise ValueError("need 0 <= k <= n and n > 0")
    z = stats.norm.ppf(0.5 + confidence / 2.0)
    p = k / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denom
    half = z * np.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return float(max(0.0, centre - half)), float(min(1.0, centre + half))


def clopper_pearson(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Exact binomial interval (conservative)."""
    a = 1.0 - confidence
    lo = 0.0 if k == 0 else stats.beta.ppf(a / 2.0, k, n - k + 1)
    hi = 1.0 if k == n else stats.beta.ppf(1.0 - a / 2.0, k + 1, n - k)
    return float(lo), float(hi)


def bootstrap_interval(
    data: ArrayLike,
    statistic: Callable[..., np.ndarray] = np.mean,
    confidence: float = 0.95,
    n_resamples: int = 2000,
    method: str = "BCa",
    seed: int = 0,
) -> tuple[float, float]:
    """Bootstrap interval of ``statistic(data, axis=...)``.

    ``statistic`` must accept an ``axis`` argument (as numpy reductions do).
    The seed is explicit so that reported intervals are reproducible.
    """
    res = stats.bootstrap(
        (np.asarray(data, dtype=np.float64),),
        statistic,
        confidence_level=confidence,
        n_resamples=n_resamples,
        method=method,
        rng=np.random.default_rng(seed),
    )
    return float(res.confidence_interval.low), float(res.confidence_interval.high)
