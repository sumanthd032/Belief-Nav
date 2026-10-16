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


def test_a_weak_half_turn_link_cannot_undo_a_strong_one():
    # Floor 6 S1 in E-07-05: segments 1 and 2 joined by 2,930 inliers; weak
    # links of the half-turn look-alike disagree with it around cycles.
    s1 = join.yaw_transform(math.radians(40.0), np.array([3.0, 0.0, 1.0]))
    s2 = join.yaw_transform(math.radians(-20.0), np.array([-2.0, -1.0, 0.0]))
    half = join.yaw_transform(math.pi, np.zeros(3))
    links = [
        join.Link("s", "s#2", s2, 400, 328, 0.1),
        join.Link("s#1", "s#2", np.linalg.inv(s1) @ s2, 4000, 2930, 0.1),
        join.Link("s", "s#1", half @ s1, 300, 205, 0.2),  # look-alike
    ]
    cfg = ReconstructionConfig()
    t, _, pruned = join.prune_cycles(["s", "s#1", "s#2"], links, "s", cfg)
    assert [lk.inliers for lk in pruned] == [205]
    assert t["s#1"] == pytest.approx(s1, abs=1e-9)


def wifi_world(n=40, seed=0):
    """Access points along a 60 m corridor; RSSI falls with distance."""
    rng = np.random.default_rng(seed)
    aps = {f"ap{i}": np.array([i * 6.0, 0.0, 0.0]) for i in range(11)}

    def scan(p):
        return {b: -40 - 1.2 * float(np.linalg.norm(p - q)) for b, q in aps.items()
                if np.linalg.norm(p - q) < 25}  # fmt: skip

    ref = [join.WifiSample(5, np.array([x, 1.4, 0.0]), scan(np.array([x, 0, 0])))
           for x in np.linspace(0, 60, n)]  # fmt: skip
    _ = rng
    return ref, scan


def test_wifi_accepts_the_right_link_and_rejects_a_look_alike():
    ref, scan = wifi_world()
    # The moved frame walked x in 10..20 m; its own frame is shifted by 7 m.
    shift = np.array([7.0, 0.0, 0.0])
    moved = [
        join.WifiSample(5, np.array([x, 1.4, 0.0]) - shift, scan(np.array([x, 0, 0])))
        for x in (10, 12, 14, 16, 18)
    ]
    samples = {"a": ref, "b": moved}
    cfg = ReconstructionConfig()
    right = join.Link("a", "b", join.yaw_transform(0.0, shift), 50, 40, 0.1)
    err, n = join.wifi_error(right, samples, cfg)
    assert n == 5 and err < 3.0
    far = join.yaw_transform(0.0, shift + np.array([30.0, 0.0, 0.0]))
    look_alike = join.Link("a", "b", far, 50, 40, 0.1)
    err, _ = join.wifi_error(look_alike, samples, cfg)
    assert err > cfg.join_wifi_max_m


def test_wifi_needs_scans_on_a_shared_floor():
    ref, scan = wifi_world()
    moved = [join.WifiSample(6, np.zeros(3), scan(np.zeros(3))) for _ in range(5)]
    lk = join.Link("a", "b", np.eye(4), 50, 40, 0.1)
    assert join.wifi_error(lk, {"a": ref, "b": moved}, ReconstructionConfig()) == (
        None,
        0,
    )


def test_fixed_session_links_win_over_fitted_ones_and_are_never_pruned():
    bent = join.yaw_transform(math.radians(10.0), np.array([1.0, 0.0, 0.0]))
    links = [
        join.Link("s", "s#1", bent, 80, 38, 0.2),  # a weak fitted segment link
        join.Link("s", "s#1", np.eye(4), 0, 0, float("nan"), fixed=True),
    ]
    t, used, pruned = join.prune_cycles(
        ["s", "s#1"], links, "s", ReconstructionConfig()
    )
    assert used[0].fixed
    assert t["s#1"] == pytest.approx(np.eye(4))
    assert pruned == [links[0]]


def test_floor_climbs_come_from_the_bridges_own_tracks():
    from beliefnav_core import frames as fr
    from beliefnav_map.keyframes import Keyframe

    def kf(i, session, floor, y):
        return Keyframe(
            id=f"{session}/{i}", session=session, t_ns=i, image="", floor=floor,
            T_A_Cgl=fr.to_row_major(fr.se3(np.eye(3), [0.0, y, 0.0])),
            fx=1, fy=1, cx=0, cy=0, w=1, h=1, sharpness=1.0,
        )  # fmt: skip

    kfs = [kf(i, "B1", 5, 0.0) for i in range(5)]
    # Up the stairs, still labelled floor 5 until the Stairs end tap.
    kfs += [kf(10 + i, "B1", 5, 0.6 * i) for i in range(1, 6)]
    kfs += [kf(i, "B1", 6, 3.6) for i in range(5)]
    kfs += [kf(i, "B2", 5, 1.0) for i in range(5)] + [
        kf(i, "B2", 6, 4.5) for i in range(5)
    ]
    kfs += [kf(i, "S1", 5, 9.0) for i in range(5)]  # not a bridge: ignored
    climbs = join.floor_climbs(kfs, frozenset({"B1", "B2"}))
    assert climbs == {6: pytest.approx(3.55)}
