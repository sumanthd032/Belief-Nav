import math

import numpy as np
import pytest

from beliefnav_core.config import ReconstructionConfig
from beliefnav_map import join


def test_fit_yaw_recovers_a_turn_and_shift():
    rng = np.random.default_rng(1)
    src = rng.uniform(-10, 10, (50, 3))
    truth = join.yaw_transform(math.radians(37.0), np.array([2.0, 3.57, -5.0]))
    tgt = src @ truth[:3, :3].T + truth[:3, 3]
    assert join.fit_yaw(src, tgt) == pytest.approx(truth, abs=1e-9)


def test_fit_link_ignores_outliers():
    rng = np.random.default_rng(2)
    xb = rng.uniform(-20, 20, (200, 3))
    truth = join.yaw_transform(math.radians(-120.0), np.array([4.0, -3.6, 1.0]))
    xa = xb @ truth[:3, :3].T + truth[:3, 3] + rng.normal(0, 0.02, (200, 3))
    xa[:60] = rng.uniform(-20, 20, (60, 3))  # 30% wrong matches
    lk = join.fit_link("a", "b", xa, xb, ReconstructionConfig())
    assert lk is not None
    assert 135 <= lk.inliers <= 145
    assert lk.T_a_from_b == pytest.approx(truth, abs=0.02)
    assert lk.rmse_m < 0.06


def test_fit_link_needs_enough_pairs():
    xb = np.random.default_rng(3).uniform(-5, 5, (10, 3))
    assert join.fit_link("a", "b", xb, xb, ReconstructionConfig()) is None


def test_spanning_tree_chains_the_strongest_links():
    t_ab = join.yaw_transform(0.3, np.array([1.0, 0.0, 0.0]))
    t_bc = join.yaw_transform(-0.5, np.array([0.0, 3.6, 2.0]))
    weak = join.yaw_transform(1.0, np.zeros(3))  # a wrong, weak shortcut
    links = [
        join.Link("a", "b", t_ab, 100, 90, 0.05),
        join.Link("b", "c", t_bc, 80, 70, 0.05),
        join.Link("a", "c", weak, 40, 31, 0.2),
    ]
    t, used = join.spanning_tree(["a", "b", "c", "d"], links, "a")
    assert set(t) == {"a", "b", "c"}  # d has no link
    assert t["c"] == pytest.approx(t_ab @ t_bc)
    assert len(used) == 2


def test_spanning_tree_inverts_links_that_point_the_other_way():
    t_ab = join.yaw_transform(0.3, np.array([1.0, 0.0, 0.0]))
    t, _ = join.spanning_tree(["b", "a"], [join.Link("a", "b", t_ab, 50, 40, 0.1)], "b")
    assert t["a"] == pytest.approx(np.linalg.inv(t_ab))


def test_a_same_session_link_must_stay_near_identity():
    rng = np.random.default_rng(4)
    xb = rng.uniform(-10, 10, (100, 3))
    flight = join.yaw_transform(math.radians(-108.0), np.array([0.5, -1.8, 0.3]))
    xa = xb @ flight[:3, :3].T + flight[:3, 3]
    cfg = ReconstructionConfig()
    assert join.fit_link("s", "s#1", xa, xb, cfg) is not None
    assert join.fit_link("s", "s#1", xa, xb, cfg, near_identity=True) is None
    small = join.yaw_transform(math.radians(4.0), np.array([0.6, 0.1, 0.0]))
    xa = xb @ small[:3, :3].T + small[:3, 3]
    lk = join.fit_link("s", "s#1", xa, xb, cfg, near_identity=True)
    assert lk.T_a_from_b == pytest.approx(small, abs=1e-6)


def test_cycle_residual_flags_a_disagreeing_link():
    t_ab = join.yaw_transform(0.0, np.array([1.0, 0.0, 0.0]))
    t_bc = join.yaw_transform(0.0, np.array([1.0, 0.0, 0.0]))
    bad_ac = join.yaw_transform(0.0, np.array([2.0, 3.6, 0.0]))
    links = [
        join.Link("a", "b", t_ab, 100, 90, 0.05),
        join.Link("b", "c", t_bc, 100, 80, 0.05),
        join.Link("a", "c", bad_ac, 50, 40, 0.1),
    ]
    t, used = join.spanning_tree(["a", "b", "c"], links, "a")
    (r,) = join.cycle_residuals(t, links, used)
    assert r["shift_m"] == pytest.approx(3.6)


def test_prune_cycles_drops_the_weak_wrong_link():
    t_ab = join.yaw_transform(0.2, np.array([1.0, 0.0, 0.0]))
    t_bc = join.yaw_transform(-0.4, np.array([0.0, 3.6, 2.0]))
    t_cd = join.yaw_transform(0.1, np.array([2.0, 0.0, 0.0]))
    wrong = join.yaw_transform(1.3, np.array([20.0, 0.0, -5.0]))  # look-alike
    links = [
        join.Link("a", "b", t_ab, 300, 200, 0.1),
        join.Link("b", "c", t_bc, 200, 150, 0.1),
        join.Link("c", "d", t_cd, 100, 90, 0.1),
        join.Link("a", "c", t_ab @ t_bc, 80, 60, 0.1),  # agrees
        join.Link("a", "d", wrong, 60, 40, 0.2),
    ]
    cfg = ReconstructionConfig()
    t, used, pruned = join.prune_cycles(["a", "b", "c", "d"], links, "a", cfg)
    assert [(lk.a, lk.b) for lk in pruned] == [("a", "d")]
    assert t["d"] == pytest.approx(t_ab @ t_bc @ t_cd)
    assert join.cycle_residuals(
        t, [lk for lk in links if lk.b != "d" or lk.a != "a"], used
    )


def test_a_strong_wrong_link_is_outvoted_when_weaker_links_agree():
    good = join.yaw_transform(0.0, np.array([1.0, 0.0, 0.0]))
    wrong = join.yaw_transform(0.0, np.array([9.0, 0.0, 0.0]))
    links = [
        join.Link("a", "b", wrong, 500, 400, 0.1),  # strongest, but wrong
        join.Link("a", "c", good, 100, 80, 0.1),
        join.Link("c", "b", np.eye(4), 100, 80, 0.1),
        join.Link("a", "x", good, 100, 70, 0.1),
        join.Link("x", "b", np.eye(4), 100, 70, 0.1),
    ]
    cfg = ReconstructionConfig()
    t, _, pruned = join.prune_cycles(["a", "b", "c", "x"], links, "a", cfg)
    assert [(lk.a, lk.b) for lk in pruned] == [("a", "b")]
    assert t["b"] == pytest.approx(good)
