import numpy as np
import pytest

from beliefnav_core.config import NeedConfig
from beliefnav_need.distances import Distances
from beliefnav_need.fit import labels
from beliefnav_need.search import (
    CalItem,
    build_problem,
    choose_set,
    fit_cost_aware,
    plan,
)

CFG = NeedConfig()


@pytest.fixture(scope="module")
def items(pipe, world, needs):
    dist = Distances(world.nav, step_free=False)
    help_nav = world.places[world.help_desk].node.nav_node
    held = [n for n in needs if n.split != "train"]
    rng = np.random.default_rng(3)
    rng.shuffle(held)
    out = []
    for n in held[:1500]:
        sc = pipe.score(n.text, n.time_local)
        prob = build_problem(pipe, sc, dist, [(n.start_node, 1.0)], help_nav, CFG)
        out.append(
            CalItem(prob, labels(pipe, sc.raw, n.satisfying), bool(n.satisfying))
        )
    return out


@pytest.fixture(scope="module")
def fitted(items):
    return fit_cost_aware(items[:900], items[900:1200], CFG.alpha, CFG)


def test_named_needs_are_lookups(pipe, world):
    dist = Distances(world.nav, step_free=False)
    help_nav = world.places[world.help_desk].node.nav_node
    sc = pipe.score("Take me to LAB 3", world_time())
    prob = build_problem(pipe, sc, dist, [("F5-C-03", 1.0)], help_nav, CFG)
    assert prob.exclusive
    members = choose_set(prob, None, 0.0, CFG)
    ids = sorted(pipe.cards[int(sc.index[k])].id for k in members)
    assert ids == ["F4-R-LAB3", "F5-R-LAB3", "F6-R-LAB3"]
    first = pipe.cards[int(sc.index[plan(prob, members, CFG).order[0]])]
    assert first.id == "F5-R-LAB3", "the lab on the user's floor comes first"


def test_cost_aware_fit_picks_the_cheapest_lambda(fitted):
    ca = fitted
    assert set(ca.thresholds) == set(CFG.lambda_grid)
    assert ca.mean_cost[ca.lam] == min(ca.mean_cost.values())
    assert ca.mean_cost[ca.lam] <= ca.mean_cost[0.0]


def test_cost_aware_sets_keep_coverage(items, fitted):
    ca, test = fitted, items[1200:]
    for lam in (0.0, ca.lam):
        th = ca.thresholds[lam]
        hits = [
            bool(x.satisfies[choose_set(x.problem, th, lam, CFG)].any())
            for x in test
            if not x.problem.exclusive and x.satisfiable
        ]
        assert np.mean(hits) >= 1 - CFG.alpha - 0.04


def test_plans_stay_inside_the_set(items, fitted):
    ca = fitted
    for x in items[1200:1300]:
        members = choose_set(x.problem, ca.threshold(), ca.lam, CFG)
        p = plan(x.problem, members, CFG)
        assert set(p.order) <= set(members.tolist())
        assert p.expected_cost <= x.problem.fail0 + 1e-9


def world_time():
    from datetime import datetime

    from beliefnav_sim.need_world import IST

    return datetime(2026, 10, 14, 11, 30, tzinfo=IST)


def test_needs_missed_by_retrieval_count_against_coverage(items, fitted):
    missed = [
        x
        for x in items
        if not x.problem.exclusive and x.satisfiable and not x.satisfies.any()
    ]
    # Every such need sits above any finite threshold: it is never covered.
    for x in missed:
        members = choose_set(x.problem, fitted.threshold(), fitted.lam, CFG)
        assert not x.satisfies[members].any()


def test_unknown_start_uses_the_mean_cost_from_anywhere(pipe, world):
    dist = Distances(world.nav, step_free=False)
    help_nav = world.places[world.help_desk].node.nav_node
    sc = pipe.score("Where is the xerox?", world_time())
    prob = build_problem(pipe, sc, dist, [], help_nav, CFG)
    assert not prob.start_known
    navs = [pipe.cards[int(i)].nav_node for i in sc.index]
    cols = dist.all_pairs[:, [dist.index[n] for n in navs]]
    assert np.allclose(prob.d0, [c[np.isfinite(c)].mean() for c in cols.T])
    # A target nothing reaches stays unreachable.
    lonely = Distances(world.nav, step_free=False)
    lonely.all_pairs = np.full_like(lonely.all_pairs, np.inf)
    assert np.isinf(lonely.from_anywhere(navs[:1])).all()
