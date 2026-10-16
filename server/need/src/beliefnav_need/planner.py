"""Visiting order for a candidate set (docs/07 §6).

Costs: ``d0[c]`` from the (belief-averaged) start to candidate c,
``d[a, b]`` between candidates, ``fail0`` and ``fail[c]`` for giving up
(walking to the help desk plus a penalty) from the start or from c. The
searcher may give up at any point, so a plan can stop before the set is
exhausted. With independent outcomes, the chance that c fails given that the
visited set S failed is ``1 - p_c``; with exclusive outcomes (exactly one of
the named rooms is meant) it is ``1 - p_c / (1 - sum_S p)``. Either way it
depends only on S, so the dynamic program over (S, current place) is exact.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

GreedyRule = Literal["nearest", "probability", "ratio"]
# Probabilities below this are treated as certain failure in exclusive mode.
TINY = 1e-12


@dataclass(frozen=True)
class Plan:
    order: tuple[int, ...]
    expected_cost: float


def _fail_prob(p: NDArray, visited_p: float, c: int, exclusive: bool) -> float:
    if not exclusive:
        return 1.0 - p[c]
    remaining = 1.0 - visited_p
    if remaining <= TINY:
        return 1.0
    return 1.0 - min(1.0, p[c] / remaining)


def expected_cost(
    order: Sequence[int],
    p: ArrayLike,
    d0: ArrayLike,
    d: ArrayLike,
    fail0: float,
    fail: ArrayLike,
    exclusive: bool = False,
) -> float:
    pv = np.asarray(p, dtype=np.float64)
    d0v = np.asarray(d0, dtype=np.float64)
    dm = np.asarray(d, dtype=np.float64)
    fv = np.asarray(fail, dtype=np.float64)
    if not order:
        return float(fail0)
    reach = 1.0
    visited_p = 0.0
    cost = 0.0
    prev = None
    for c in order:
        cost += reach * (d0v[c] if prev is None else dm[prev, c])
        reach *= _fail_prob(pv, visited_p, c, exclusive)
        visited_p += pv[c]
        prev = c
    return float(cost + reach * fv[prev])


def plan_dp(
    p: ArrayLike,
    d0: ArrayLike,
    d: ArrayLike,
    fail0: float,
    fail: ArrayLike,
    exclusive: bool = False,
) -> Plan:
    """Exact minimum of the expected cost, O(n^2 2^n).

    Subsets are processed level by level (by size, largest first), each level
    as one array operation over all its subsets.
    """
    pv = np.asarray(p, dtype=np.float64)
    d0v = np.asarray(d0, dtype=np.float64)
    dm = np.asarray(d, dtype=np.float64)
    fv = np.asarray(fail, dtype=np.float64)
    n = len(pv)
    if n == 0:
        return Plan((), float(fail0))
    size = 1 << n
    bits = np.arange(n)
    masks = np.arange(size)
    member = (masks[:, None] >> bits[None, :]) & 1 == 1
    mask_p = member @ pv
    level = member.sum(axis=1)
    if exclusive:
        remaining = 1.0 - mask_p
        safe = np.where(remaining > TINY, remaining, 1.0)
        q = 1.0 - np.minimum(1.0, pv[None, :] / safe[:, None])
        q[remaining <= TINY] = 1.0
    else:
        q = np.broadcast_to(1.0 - pv, (size, n))
    j = np.zeros((size, n))
    choice = np.full((size, n), -1, dtype=np.int64)
    j[size - 1] = fv
    for k in range(n - 1, -1, -1):
        ms = masks[level == k]
        nxt_mask = ms[:, None] | (1 << bits)[None, :]
        nxt = q[ms] * j[nxt_mask, bits[None, :]]
        nxt[member[ms]] = np.inf
        vals = dm[None, :, :] + nxt[:, None, :]
        best = np.argmin(vals, axis=2)
        go = np.take_along_axis(vals, best[:, :, None], axis=2)[:, :, 0]
        stop = fv[None, :] <= go
        j[ms] = np.where(stop, fv[None, :], go)
        choice[ms] = np.where(stop, -1, best)
    start_vals = d0v + q[0] * j[1 << bits, bits]
    c0 = int(np.argmin(start_vals))
    if fail0 <= start_vals[c0]:
        return Plan((), float(fail0))
    order = [c0]
    mask = 1 << c0
    while True:
        c = int(choice[mask, order[-1]])
        if c < 0:
            break
        order.append(c)
        mask |= 1 << c
    return Plan(tuple(order), float(start_vals[c0]))


def plan_brute(
    p: ArrayLike,
    d0: ArrayLike,
    d: ArrayLike,
    fail0: float,
    fail: ArrayLike,
    exclusive: bool = False,
) -> Plan:
    """Every ordered subset, by depth-first search (for tests, n up to 8)."""
    pv = np.asarray(p, dtype=np.float64)
    d0v = np.asarray(d0, dtype=np.float64)
    dm = np.asarray(d, dtype=np.float64)
    fv = np.asarray(fail, dtype=np.float64)
    n = len(pv)
    best = [float(fail0), ()]

    def visit(order: list[int], cost: float, reach: float, visited_p: float) -> None:
        last = order[-1]
        total = cost + reach * fv[last]
        if total < best[0]:
            best[0], best[1] = total, tuple(order)
        for c in range(n):
            if c in order:
                continue
            step = cost + reach * dm[last, c]
            r = reach * _fail_prob(pv, visited_p, c, exclusive)
            visit([*order, c], step, r, visited_p + pv[c])

    for c in range(n):
        visit([c], d0v[c], _fail_prob(pv, 0.0, c, exclusive), pv[c])
    return Plan(tuple(best[1]), float(best[0]))


def plan_greedy(
    p: ArrayLike,
    d0: ArrayLike,
    d: ArrayLike,
    fail0: float,
    fail: ArrayLike,
    rule: GreedyRule,
    exclusive: bool = False,
) -> Plan:
    """Baselines: visit every candidate, choosing the next one by a rule."""
    pv = np.asarray(p, dtype=np.float64)
    d0v = np.asarray(d0, dtype=np.float64)
    dm = np.asarray(d, dtype=np.float64)
    left = set(range(len(pv)))
    order: list[int] = []
    while left:
        here = d0v if not order else dm[order[-1]]

        def key(c: int, here: NDArray = here) -> float:
            if rule == "nearest":
                return here[c]
            if rule == "probability":
                return -pv[c]
            return here[c] / pv[c] if pv[c] > 0.0 else math.inf

        c = min(sorted(left), key=key)
        order.append(c)
        left.remove(c)
    return Plan(tuple(order), expected_cost(order, p, d0, d, fail0, fail, exclusive))
