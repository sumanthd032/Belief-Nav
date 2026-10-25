"""From scored candidates to a set and a visiting plan (docs/07 §5.3b, §6).

A ``SearchProblem`` holds, for one need in one context, every retrieved
candidate's satisfaction probability and walking costs. ``choose_set`` applies
the cost-aware conformal threshold for one lambda; ``plan`` runs the exact DP
on the chosen members. ``fit_cost_aware`` fits a threshold per lambda on the
first calibration split and picks lambda by the mean DP expected walking cost
on the second, counting a clarifying question where the set is too large.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.config import NeedConfig
from beliefnav_need.cards import PlaceCard
from beliefnav_need.classify import NAMED_PLACE
from beliefnav_need.conformal import (
    MondrianThresholds,
    conformal_set,
    cost_scores,
    fit_mondrian,
    nonconformity,
)
from beliefnav_need.distances import Distances
from beliefnav_need.pipeline import NeedPipeline, Scored
from beliefnav_need.planner import Plan, plan_dp


@dataclass(frozen=True)
class SearchProblem:
    scored: Scored
    p: NDArray[np.float64]
    d0: NDArray[np.float64]
    d: NDArray[np.float64]
    fail0: float
    fail: NDArray[np.float64]
    exclusive: bool
    named_rooms: tuple[int, ...]
    """Positions of the rooms the need names (a lookup, D-0054)."""
    places: tuple[PlaceCard, ...]
    """The card at each position."""
    start_known: bool = True
    """False when the request had no belief; ``d0`` is then the mean cost from
    anywhere (D-0204)."""

    @property
    def need_class(self) -> str:
        return self.scored.need_class


def build_problem(
    pipe: NeedPipeline,
    scored: Scored,
    dist: Distances,
    starts: Sequence[tuple[str, float]],
    help_desk_nav: str,
    cfg: NeedConfig,
) -> SearchProblem:
    navs = [pipe.cards[int(i)].nav_node for i in scored.index]
    start_known = len(starts) > 0
    if start_known:
        d0 = dist.from_belief(starts, navs)
        fail0 = (
            float(dist.from_belief(starts, [help_desk_nav])[0]) + cfg.fallback_penalty_m
        )
    else:
        # Position not known yet: a typical start, so the cost-aware scores keep
        # their scale; the phone sends the need again once it knows.
        d0 = dist.from_anywhere(navs)
        fail0 = float(dist.from_anywhere([help_desk_nav])[0]) + cfg.fallback_penalty_m
    d = dist.matrix(navs, navs)
    fail = dist.matrix(navs, [help_desk_nav])[:, 0] + cfg.fallback_penalty_m
    p = scored.p.copy()
    # Unreachable places (for example upstairs on a step-free route) cannot help.
    p[~np.isfinite(d0)] = 0.0
    named = tuple(
        k
        for k, i in enumerate(scored.index)
        if int(i) in scored.raw.named and pipe.cards[int(i)].kind == "ROOM"
    )
    exclusive = scored.need_class == NAMED_PLACE
    if exclusive:
        p = np.zeros(len(p))
        reachable = [k for k in named if np.isfinite(d0[k])]
        p[reachable] = 1.0 / max(1, len(named))
    places = tuple(pipe.cards[int(i)] for i in scored.index)
    return SearchProblem(
        scored, p, d0, d, fail0, fail, exclusive, named, places, start_known
    )


def lambda_scores(problem: SearchProblem, lam: float, cfg: NeedConfig) -> NDArray:
    d0 = np.where(np.isfinite(problem.d0), problem.d0, 0.0)
    return cost_scores(problem.p, d0, lam, cfg.distance_ref_m)


def choose_set(
    problem: SearchProblem, th: MondrianThresholds, lam: float, cfg: NeedConfig
) -> NDArray[np.int64]:
    """Positions in the set, best cost-aware score first."""
    if problem.exclusive:
        return np.asarray(problem.named_rooms, dtype=np.int64)
    s = lambda_scores(problem, lam, cfg)
    members = conformal_set(s, th.threshold(problem.need_class))
    return members[problem.p[members] > 0.0]


def plan(problem: SearchProblem, members: Sequence[int], cfg: NeedConfig) -> Plan:
    """The DP over the members (the most probable ``dp_max_candidates``)."""
    m = np.asarray(members, dtype=np.int64)
    if len(m) > cfg.dp_max_candidates:
        m = m[np.argsort(-problem.p[m], kind="stable")[: cfg.dp_max_candidates]]
    sub = plan_dp(
        problem.p[m],
        problem.d0[m],
        problem.d[np.ix_(m, m)],
        problem.fail0,
        problem.fail[m],
        exclusive=problem.exclusive,
    )
    return Plan(tuple(int(m[k]) for k in sub.order), sub.expected_cost)


@dataclass(frozen=True)
class CalItem:
    """A calibration need: its search problem, which retrieved positions
    satisfy it, and whether anything in the building satisfies it."""

    problem: SearchProblem
    satisfies: NDArray[np.bool_]
    satisfiable: bool


@dataclass(frozen=True)
class CostAware:
    thresholds: dict[float, MondrianThresholds]
    mean_cost: dict[float, float]
    lam: float

    def threshold(self) -> MondrianThresholds:
        return self.thresholds[self.lam]


def fit_thresholds(
    items: Sequence[CalItem], lam: float, alpha: float, cfg: NeedConfig
) -> MondrianThresholds:
    # A need whose satisfying places were not retrieved has an infinite score
    # (docs/07 §5.3); dropping it would overstate coverage.
    usable = [x for x in items if not x.problem.exclusive and x.satisfiable]
    r = [nonconformity(lambda_scores(x.problem, lam, cfg), x.satisfies) for x in usable]
    classes = [x.problem.need_class for x in usable]
    return fit_mondrian(r, classes, alpha, cfg.delta, cfg.min_calibration_per_class)


def set_cost(problem: SearchProblem, members: Sequence[int], cfg: NeedConfig) -> float:
    """DP expected walking cost, plus the clarifying question if one is due."""
    ask = cfg.clarify_cost_m if len(members) > cfg.max_set_size else 0.0
    return plan(problem, members, cfg).expected_cost + ask


def mean_expected_cost(
    items: Sequence[CalItem], th: MondrianThresholds, lam: float, cfg: NeedConfig
) -> float:
    costs = [
        set_cost(x.problem, choose_set(x.problem, th, lam, cfg), cfg)
        for x in items
        if not x.problem.exclusive and x.satisfiable
    ]
    return float(np.mean(costs))


def fit_cost_aware(
    cal1: Sequence[CalItem],
    cal2: Sequence[CalItem],
    alpha: float,
    cfg: NeedConfig,
    lambdas: Sequence[float] | None = None,
) -> CostAware:
    grid = tuple(cfg.lambda_grid if lambdas is None else lambdas)
    thresholds = {lam: fit_thresholds(cal1, lam, alpha, cfg) for lam in grid}
    mean_cost = {
        lam: mean_expected_cost(cal2, thresholds[lam], lam, cfg) for lam in grid
    }
    best = min(grid, key=lambda lam: (mean_cost[lam], lam))
    return CostAware(thresholds, mean_cost, best)
