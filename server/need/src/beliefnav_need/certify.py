"""Learn-then-Test certification of the whole need loop (docs/07 §6.4).

A setting theta = (lambda, set level, tau_v) fixes the cost-aware score, the
conformal threshold (the Mondrian PAC threshold at that level, fitted on the
first calibration split) and the verifier's accept threshold. Its risk is the
chance of a bad outcome: ending at a place that does not satisfy the need,
or giving up while a satisfying place exists. Risks are estimated by
replaying calibration needs through the full loop (set, clarifying question,
DP order, verification, replanning). The first split orders the settings by
estimated risk; fixed-sequence binomial tests on the second split certify
them with family-wise error at most delta. Among certified settings the one
with the least mean walking is used.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.calibration import learn_then_test
from beliefnav_core.config import NeedConfig
from beliefnav_need.clarify import choose_question
from beliefnav_need.conformal import MondrianThresholds
from beliefnav_need.planner import GreedyRule
from beliefnav_need.search import SearchProblem, choose_set
from beliefnav_need.verify import SearchOutcome, VerifierCalibration, run_search


@dataclass(frozen=True)
class Theta:
    lam: float
    level: float
    """The conformal miscoverage level used to fit the set threshold."""
    tau_v: float


@dataclass(frozen=True)
class ReplayItem:
    problem: SearchProblem
    satisfies: NDArray[np.bool_]
    true_d0: NDArray[np.float64]
    true_fail0: float
    p_yes: NDArray[np.float64]
    """The verifier's answer at each position, drawn once (common random numbers)."""
    satisfiable: bool
    """Some place in the building satisfies the need at that time."""


@dataclass(frozen=True)
class Replay:
    outcome: SearchOutcome
    asked: bool
    set_size: int
    bad: bool


def is_bad(outcome: SearchOutcome, satisfiable: bool) -> bool:
    return outcome.end == "false_accept" or (outcome.end == "help_desk" and satisfiable)


def clarified(
    item: ReplayItem, members: NDArray[np.int64], cfg: NeedConfig
) -> tuple[NDArray[np.int64], bool]:
    """Ask one question when the set is too large; the simulated person picks
    the most probable answer that holds a satisfying place."""
    if len(members) <= cfg.max_set_size:
        return members, False
    prob = item.problem
    q = choose_question(
        [prob.places[int(k)] for k in members],
        prob.p[members],
        cfg.clarify_max_options,
    )
    if q is None:
        return members, False
    w = prob.p[members]
    options = sorted(range(len(q.options)), key=lambda o: -w[list(q.groups[o])].sum())
    good = [o for o in options if item.satisfies[members[list(q.groups[o])]].any()]
    pick = good[0] if good else options[0]
    return members[list(q.groups[pick])], True


def replay(
    item: ReplayItem,
    theta: Theta,
    th: MondrianThresholds,
    calib: VerifierCalibration,
    cfg: NeedConfig,
    confirm_on_arrival: bool = False,
    rule: GreedyRule | None = None,
) -> Replay:
    members = choose_set(item.problem, th, theta.lam, cfg)
    size = len(members)
    members, asked = clarified(item, members, cfg)

    def verifier(c: int, sat: bool) -> float:
        return float(item.p_yes[c])

    out = run_search(
        item.problem,
        members,
        item.satisfies,
        item.true_d0,
        item.true_fail0,
        verifier,
        calib,
        cfg,
        confirm_on_arrival=confirm_on_arrival,
        rule=rule,
    )
    return Replay(out, asked, size, is_bad(out, item.satisfiable))


@dataclass(frozen=True)
class Certification:
    grid: tuple[Theta, ...]
    order: tuple[int, ...]
    pvalues: NDArray[np.float64]
    certified: tuple[int, ...]
    risk: NDArray[np.float64]
    """Bad-outcome rate per setting on the testing split."""
    walk: NDArray[np.float64]
    """Mean walking per setting on the testing split."""
    chosen: Theta | None


def losses(
    items: Sequence[ReplayItem],
    grid: Sequence[Theta],
    thresholds: Callable[[float, float], MondrianThresholds],
    calibs: dict[float, VerifierCalibration],
    cfg: NeedConfig,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """(settings x needs) 0/1 losses and walking distances."""
    bad = np.zeros((len(grid), len(items)))
    walk = np.zeros((len(grid), len(items)))
    for g, theta in enumerate(grid):
        th = thresholds(theta.lam, theta.level)
        for i, item in enumerate(items):
            r = replay(item, theta, th, calibs[theta.tau_v], cfg)
            bad[g, i] = r.bad
            walk[g, i] = r.outcome.walked_m
    return bad, walk


def certify(
    learn: Sequence[ReplayItem],
    test: Sequence[ReplayItem],
    grid: Sequence[Theta],
    thresholds: Callable[[float, float], MondrianThresholds],
    calibs: dict[float, VerifierCalibration],
    cfg: NeedConfig,
) -> Certification:
    grid = tuple(grid)
    learn_bad, _ = losses(learn, grid, thresholds, calibs, cfg)
    order = tuple(int(i) for i in np.argsort(learn_bad.mean(axis=1), kind="stable"))
    test_bad, test_walk = losses(test, grid, thresholds, calibs, cfg)
    result = learn_then_test(
        test_bad, cfg.alpha_out, cfg.delta, method="fixed_sequence", order=order
    )
    certified = tuple(int(i) for i in result.certified)
    walk = test_walk.mean(axis=1)
    chosen = grid[min(certified, key=lambda i: walk[i])] if certified else None
    return Certification(
        grid, order, result.pvalues, certified, test_bad.mean(axis=1), walk, chosen
    )
