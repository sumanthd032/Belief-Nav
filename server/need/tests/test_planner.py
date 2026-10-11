import itertools

import numpy as np
import pytest

from beliefnav_need.distances import Distances
from beliefnav_need.planner import (
    expected_cost,
    plan_brute,
    plan_dp,
    plan_greedy,
)


def instance(n, seed, exclusive=False):
    rng = np.random.default_rng(seed)
    pts = rng.uniform(0, 60, size=(n + 2, 2))
    full = np.linalg.norm(pts[:, None] - pts[None], axis=2)
    d0 = full[n, :n]
    d = full[:n, :n]
    help_desk = full[n + 1]
    penalty = rng.uniform(0, 80)
    fail = help_desk[:n] + penalty
    fail0 = help_desk[n] + penalty
    if exclusive:
        p = rng.dirichlet(np.ones(n)) * rng.uniform(0.5, 1.0)
    else:
        p = rng.uniform(0, 1, size=n) ** 2
    return p, d0, d, fail0, fail


@pytest.mark.parametrize("exclusive", [False, True])
@pytest.mark.parametrize("n", range(0, 9))
def test_dp_equals_brute_force(n, exclusive):
    cases = 2 if n == 8 else 12
    for seed in range(cases):
        args = instance(n, 100 * n + seed, exclusive)
        dp = plan_dp(*args, exclusive=exclusive)
        bf = plan_brute(*args, exclusive=exclusive)
        assert dp.expected_cost == pytest.approx(bf.expected_cost, rel=1e-9, abs=1e-9)
        assert expected_cost(dp.order, *args, exclusive=exclusive) == pytest.approx(
            dp.expected_cost, rel=1e-9, abs=1e-9
        )


def test_dp_handles_non_metric_costs():
    rng = np.random.default_rng(7)
    for _ in range(20):
        n = 6
        p = rng.uniform(0, 1, n)
        d0 = rng.uniform(0, 50, n)
        d = rng.uniform(0, 50, (n, n))
        np.fill_diagonal(d, 0)
        fail = rng.uniform(20, 120, n)
        fail0 = float(rng.uniform(20, 120))
        assert plan_dp(p, d0, d, fail0, fail).expected_cost == pytest.approx(
            plan_brute(p, d0, d, fail0, fail).expected_cost
        )


def test_greedy_baselines_are_never_better():
    for seed in range(30):
        args = instance(7, seed)
        best = plan_dp(*args).expected_cost
        for rule in ("nearest", "probability", "ratio"):
            g = plan_greedy(*args, rule=rule)
            assert sorted(g.order) == list(range(7))
            assert g.expected_cost >= best - 1e-9


def test_certain_place_ends_the_plan():
    p = np.array([1.0, 0.5])
    d0 = np.array([10.0, 5.0])
    d = np.array([[0.0, 3.0], [3.0, 0.0]])
    plan = plan_dp(p, d0, d, fail0=500.0, fail=np.array([500.0, 500.0]))
    assert plan.order[-1] == 0, "nothing is visited after a sure place"


def test_hopeless_candidates_are_skipped():
    p = np.array([0.0, 0.0])
    plan = plan_dp(p, [5.0, 5.0], np.zeros((2, 2)), fail0=30.0, fail=[30.0, 30.0])
    assert plan.order == ()
    assert plan.expected_cost == 30.0


def test_exclusive_outcomes_use_conditional_chances():
    # Three equally likely rooms in a row: the second visit succeeds with
    # chance 1/2 once the first failed, the third surely.
    p = np.full(3, 1 / 3)
    d0 = np.array([10.0, 20.0, 30.0])
    d = np.abs(np.subtract.outer(d0, d0))
    cost = expected_cost((0, 1, 2), p, d0, d, 1e3, np.full(3, 1e3), exclusive=True)
    assert cost == pytest.approx(10 + (2 / 3) * 10 + (1 / 3) * 10)
    assert plan_dp(p, d0, d, 1e3, np.full(3, 1e3), exclusive=True).order == (0, 1, 2)


def test_nav_distances():
    from beliefnav_sim import need_world as nw

    w = nw.build()
    walk = Distances(w.nav, step_free=False)
    wheel = Distances(w.nav, step_free=True)
    a, b = "F5-C-00", "F5-C-10"
    assert walk.between(a, b) == pytest.approx(walk.between(b, a))
    assert walk.between(a, a) == 0.0
    up = ("F5-C-05", "F6-C-05")
    assert wheel.between(*up) >= walk.between(*up)
    assert np.isfinite(wheel.between(*up)), "the lift is step-free"
    m = walk.from_belief([("F5-C-00", 0.75), ("F4-C-00", 0.25)], ["F5-C-10"])
    expect = 0.75 * walk.between("F5-C-00", "F5-C-10") + 0.25 * walk.between(
        "F4-C-00", "F5-C-10"
    )
    assert m[0] == pytest.approx(expect)
    for x, y in itertools.combinations(["F4-C-00", "F5-C-11", "F6-C-20"], 2):
        assert walk.between(x, y) > 0
