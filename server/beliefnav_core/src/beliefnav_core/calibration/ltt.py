"""Learn-then-Test risk control (Angelopoulos et al.; docs/07 §3.5 and §6.4).

Given losses in [0, 1] for each candidate parameter on held-out data, certify
the parameters whose risk is at most ``alpha``, with family-wise error at most
``delta``. Each null hypothesis is "risk of this parameter > alpha".
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import stats


def binomial_pvalue(k: int, n: int, alpha: float) -> float:
    """Exact p-value for 0/1 losses: P(Binom(n, alpha) <= k) with k losses."""
    return float(stats.binom.cdf(k, n, alpha))


def _h1(a: float, b: float) -> float:
    """Kullback-Leibler divergence between Bernoulli(a) and Bernoulli(b)."""

    def term(p: float, q: float) -> float:
        return 0.0 if p == 0.0 else p * math.log(p / q)

    return term(a, b) + term(1.0 - a, 1.0 - b)


def hoeffding_bentkus_pvalue(risk_hat: float, n: int, alpha: float) -> float:
    """p-value for losses in [0, 1] with empirical risk ``risk_hat`` (LTT paper)."""
    hoeffding = math.exp(-n * _h1(min(risk_hat, alpha), alpha))
    bentkus = math.e * stats.binom.cdf(math.ceil(n * risk_hat), n, alpha)
    return float(min(hoeffding, bentkus, 1.0))


def fixed_sequence(pvalues: ArrayLike, order: ArrayLike, delta: float) -> list[int]:
    """Test in the given order at level delta; stop at the first failure."""
    p = np.asarray(pvalues, dtype=np.float64)
    certified = []
    for i in np.asarray(order, dtype=np.int64):
        if p[i] > delta:
            break
        certified.append(int(i))
    return certified


def bonferroni(pvalues: ArrayLike, delta: float) -> list[int]:
    p = np.asarray(pvalues, dtype=np.float64)
    return [int(i) for i in np.flatnonzero(p <= delta / len(p))]


@dataclass(frozen=True)
class LttResult:
    pvalues: NDArray[np.float64]
    certified: list[int]


def learn_then_test(
    losses: ArrayLike,
    alpha: float,
    delta: float,
    method: Literal["fixed_sequence", "bonferroni"] = "fixed_sequence",
    order: ArrayLike | None = None,
    pvalue: Literal["binomial", "hoeffding_bentkus"] = "binomial",
) -> LttResult:
    """Certify parameters from a (parameters x samples) matrix of losses.

    For ``fixed_sequence``, ``order`` lists parameters from the most to the
    least conservative (default: row order). ``binomial`` needs 0/1 losses.
    """
    loss = np.asarray(losses, dtype=np.float64)
    m, n = loss.shape
    if pvalue == "binomial":
        if not np.all((loss == 0.0) | (loss == 1.0)):
            raise ValueError("binomial p-values need 0/1 losses")
        p = np.array([binomial_pvalue(int(row.sum()), n, alpha) for row in loss])
    else:
        p = np.array(
            [hoeffding_bentkus_pvalue(float(row.mean()), n, alpha) for row in loss]
        )
    if method == "fixed_sequence":
        certified = fixed_sequence(p, np.arange(m) if order is None else order, delta)
    else:
        certified = bonferroni(p, delta)
    return LttResult(p, certified)
