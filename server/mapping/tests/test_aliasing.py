"""The S6.4 wrong-floor metrics; retrieval, matching and PnP need the GPU and
the scans, so only the decision and the counting are tested here."""

import numpy as np
import pytest

from beliefnav_core.config import AliasingConfig, LocalizationConfig
from beliefnav_map.aliasing import Fix, QueryResult, choose, ratio_ci, summarize


def q(fixes, floor=5, retrieved=(5,)):
    return QueryResult("q", "S", 0, floor, list(retrieved), fixes)


def test_the_fix_with_most_inliers_wins_unless_a_gate_drops_it():
    right = Fix(5, 80, 1.0)
    wrong = Fix(6, 120, 9.0)  # more inliers, but tilted against gravity
    assert choose([right, wrong], 15, None) is wrong
    assert choose([right, wrong], 15, 4.0) is right
    assert choose([Fix(5, 10, 0.0)], 15, None) is None  # too few inliers


def test_rates_count_returned_fixes_only():
    loc = LocalizationConfig()
    cfg = AliasingConfig(bootstrap_samples=200)
    results = (
        [q([Fix(5, 100, 1.0)])] * 6  # right
        + [q([Fix(6, 100, 8.0), Fix(5, 50, 1.0)], retrieved=(6, 5))] * 2  # wrong
        + [q([Fix(6, 20, 1.0)], retrieved=(6,))]  # wrong, few inliers
        + [q([])]  # not localized
    )
    plain = summarize(results, loc, cfg, None)
    assert plain["queries"] == 10
    assert plain["localized"]["rate"] == pytest.approx(0.9)
    assert plain["wrong_floor"]["count"] == 3
    assert plain["wrong_floor"]["rate"] == pytest.approx(3 / 9)
    assert plain["wrong_floor_of_all_queries"]["rate"] == pytest.approx(0.3)
    # Confident: at least the median inliers of right fixes (100).
    assert plain["confident_inliers"] == 100
    assert plain["confidently_wrong"]["count"] == 2
    lo, hi = plain["wrong_floor"]["ci95"]
    assert lo <= 3 / 9 <= hi
    # The gravity gate turns the two tilted wrong fixes into right ones.
    grav = summarize(results, loc, cfg, loc.gravity_gate_deg)
    assert grav["wrong_floor"]["count"] == 1
    assert grav["confidently_wrong"]["count"] == 0


def test_a_subset_restricts_every_rate():
    loc, cfg = LocalizationConfig(), AliasingConfig(bootstrap_samples=50)
    results = [q([Fix(5, 100, 0.0)])] * 3 + [q([Fix(6, 100, 0.0)], retrieved=(6,))]
    aliased = np.array([False, False, False, True])
    s = summarize(results, loc, cfg, None, aliased)
    assert s["queries"] == 1
    assert s["wrong_floor"]["rate"] == 1.0


def test_ratio_interval_covers_the_rate():
    rng = np.random.default_rng(0)
    num = rng.random(400) < 0.1
    den = np.ones(400, bool)
    lo, hi = ratio_ci(num, den, 10, 2000, np.random.default_rng(1))
    assert lo < num.mean() < hi
    assert hi - lo < 0.1


def test_drift_measures_arcore_against_the_map():
    from beliefnav_core import frames as fr
    from beliefnav_map.aliasing import drift

    loc, cfg = LocalizationConfig(), AliasingConfig()
    theta = 0.7  # ARCore's frame is turned against the map's
    results = []
    for k in range(80):
        truth = np.array([2.0 * k, 1.5, 0.0])
        r_a = fr.rot_y(-theta)
        t_cv = fr.se3(r_a, r_a @ (1.02 * truth))  # ARCore over-reads by 2%
        t_gl = fr.cv_from_gl(t_cv)  # F is its own inverse
        cam_from_map = np.c_[np.eye(3), -truth].tolist()
        results.append(
            QueryResult(
                f"q{k}",
                "S2",
                k,
                5,
                [5],
                [Fix(5, 100, 0.5, cam_from_map)],
                T_A_Cgl=t_gl.reshape(-1).tolist(),
            )
        )
    d = drift(results, loc, cfg, loc.gravity_gate_deg)
    assert d["100m"]["median_m"] == pytest.approx(2.0, rel=0.05)
    assert d["50m"]["median_percent"] == pytest.approx(2.0, rel=0.05)
    assert d["100m"]["n"] > 0


def test_a_fix_in_a_look_alike_place_is_a_wrong_place():
    from beliefnav_core import frames as fr
    from beliefnav_map.aliasing import place_labels

    loc, cfg = LocalizationConfig(), AliasingConfig()
    results = []
    for k in range(40):
        truth = np.array([2.0 * k, 1.5, 0.0])
        r_a = fr.rot_y(0.4)
        t_gl = fr.cv_from_gl(fr.se3(r_a, r_a @ truth))
        seen = truth + (np.array([0.0, 0.0, 20.0]) if k == 20 else 0.0)
        fixes = [Fix(5, 300, 0.5, np.c_[np.eye(3), -seen].tolist())]
        if k == 30:
            fixes = [Fix(6, 300, 0.5, np.c_[np.eye(3), -truth].tolist())]
        results.append(
            QueryResult(
                f"q{k}", "S2", k, 5, [5], fixes, T_A_Cgl=t_gl.reshape(-1).tolist()
            )
        )
    labels = place_labels(results, loc, cfg, None)
    assert labels[20] == "wrong_place"
    assert labels[30] == "wrong_floor"
    assert labels.count("right") == 38
    s = summarize(results, loc, cfg, None)
    assert s["wrong_place"]["count"] == 1
    assert s["misleading"]["count"] == 2
