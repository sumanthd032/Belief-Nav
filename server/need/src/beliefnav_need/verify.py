"""Closed-loop verification and replanning (docs/07 §6.3).

At each target the verifier returns ``p_yes``; it says yes when ``p_yes`` is at
least ``tau_v``. Its sensitivity and specificity at that threshold, measured
on labelled frames, turn the answer into a posterior by Bayes' rule. A "no"
that leaves the target below ``replan_threshold`` fails it and the DP is
re-solved from there over the rest; a "no" that leaves real doubt is settled
by the one-tap question to the user. ``run_search`` replays one need through
this loop with known ground truth, for Learn-then-Test (§6.4) and evaluation.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from beliefnav_core.config import NeedConfig
from beliefnav_need.planner import GreedyRule, plan_dp, plan_greedy
from beliefnav_need.search import SearchProblem

# Laplace smoothing of the confusion counts.
PSEUDO_COUNT = 1.0

End = Literal["satisfied", "false_accept", "help_desk"]


@dataclass(frozen=True)
class VerifierCalibration:
    tau: float
    sensitivity: float
    """P(says yes | the place satisfies)."""
    specificity: float
    """P(says no | it does not)."""

    @classmethod
    def fit(
        cls, p_yes: ArrayLike, satisfies: ArrayLike, tau: float
    ) -> VerifierCalibration:
        p = np.asarray(p_yes, dtype=np.float64)
        y = np.asarray(satisfies, dtype=bool)
        yes = p >= tau
        k = PSEUDO_COUNT
        sens = (np.sum(yes & y) + k) / (np.sum(y) + 2 * k)
        spec = (np.sum(~yes & ~y) + k) / (np.sum(~y) + 2 * k)
        return cls(tau, float(sens), float(spec))

    def posterior(self, p: float, said_yes: bool) -> float:
        """``P(satisfies | answer)`` from the prior ``p``."""
        if said_yes:
            num = p * self.sensitivity
            den = num + (1.0 - p) * (1.0 - self.specificity)
        else:
            num = p * (1.0 - self.sensitivity)
            den = num + (1.0 - p) * self.specificity
        return float(num / den) if den > 0.0 else p


@dataclass(frozen=True)
class SearchOutcome:
    end: End
    walked_m: float
    visits: int
    user_checks: int
    stopped_at: int | None
    """Position of the place where the search ended (None at the help desk)."""


def _replan(
    problem: SearchProblem,
    p: NDArray[np.float64],
    left: list[int],
    here: int | None,
    cfg: NeedConfig,
    rule: GreedyRule | None = None,
) -> list[int]:
    if not left:
        return []
    m = np.asarray(sorted(left, key=lambda c: -p[c])[: cfg.dp_max_candidates])
    d0 = problem.d0[m] if here is None else problem.d[here, m]
    fail0 = problem.fail0 if here is None else problem.fail[here]
    args = (p[m], d0, problem.d[np.ix_(m, m)], fail0, problem.fail[m])
    if rule is None:
        sub = plan_dp(*args, exclusive=problem.exclusive)
    else:
        sub = plan_greedy(*args, rule=rule, exclusive=problem.exclusive)
    return [int(m[k]) for k in sub.order]


def run_search(
    problem: SearchProblem,
    members: ArrayLike,
    satisfies: ArrayLike,
    true_d0: ArrayLike,
    true_fail0: float,
    verifier: Callable[[int, bool], float],
    calib: VerifierCalibration,
    cfg: NeedConfig,
    confirm_on_arrival: bool = False,
    rule: GreedyRule | None = None,
) -> SearchOutcome:
    """One closed-loop search with ground truth ``satisfies`` (per position).

    ``true_d0`` and ``true_fail0`` are costs from the true start (the plan
    uses the belief-averaged ones). ``verifier(c, sat)`` gives the ``p_yes``
    seen at position ``c``.
    Named-room lookups are checked by the user, who reads the door plate.
    With ``confirm_on_arrival`` the user is the final judge everywhere. A
    greedy ``rule`` replaces the DP (the baselines of docs/09 §5).
    """
    truth = np.asarray(satisfies, dtype=bool)
    p = problem.p.copy()
    left = [int(c) for c in np.asarray(members) if p[int(c)] > 0.0]
    here: int | None = None
    walked = 0.0
    visits = 0
    checks = 0
    order = _replan(problem, p, left, here, cfg, rule)
    while order:
        c = order[0]
        walked += float(np.asarray(true_d0)[c]) if here is None else problem.d[here, c]
        here = c
        visits += 1
        left.remove(c)
        sat = bool(truth[c])
        if problem.exclusive or confirm_on_arrival:
            checks += 1
            if sat:
                return SearchOutcome("satisfied", walked, visits, checks, c)
            if problem.exclusive:
                # Exactly one named room is meant: renormalise the others.
                p[left] = p[left] / max(1e-12, 1.0 - p[c])
            p[c] = 0.0
            order = _replan(problem, p, left, here, cfg, rule)
            continue
        said_yes = verifier(c, sat) >= calib.tau
        if said_yes:
            end: End = "satisfied" if sat else "false_accept"
            return SearchOutcome(end, walked, visits, checks, c)
        post = calib.posterior(p[c], said_yes=False)
        if post >= cfg.replan_threshold:
            # Real doubt: ask the person with one tap; they can see the place.
            checks += 1
            if sat:
                return SearchOutcome("satisfied", walked, visits, checks, c)
        p[c] = 0.0
        order = _replan(problem, p, left, here, cfg, rule)
    walked += (problem.fail[here] if here is not None else true_fail0) - (
        cfg.fallback_penalty_m
    )
    return SearchOutcome("help_desk", walked, visits, checks, None)
