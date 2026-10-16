"""The S6.4 belief replay's inputs; the replay itself needs the floor maps,
the E-06-04 fixes and the Kotlin runner, so only the pieces are tested."""

import math

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.config import AliasingConfig, LocalizationConfig
from beliefnav_eval.belief_replay import (
    BeliefReplayConfig,
    fix_pose,
    nav_graph,
    residual_cov,
    truth_alignments,
)
from beliefnav_map.aliasing import Fix, QueryResult


def test_nav_graph_follows_the_path_and_leaves_gaps_open():
    cfg = BeliefReplayConfig()
    path = [[0.5 * k, 1.5, 0.0] for k in range(21)] + [[30.0, 1.5, 0.0]]
    nav = nav_graph({5: np.array(path)}, cfg, "v-1")
    xs = [n.xyz[0] for n in nav.nodes]
    assert xs == [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 30.0]
    assert all(n.xyz[1] == pytest.approx(1.5 - cfg.eye_height_m) for n in nav.nodes)
    # Five edges along the corridor; the 20 m jump gets none.
    assert len(nav.edges) == 5
    assert max(e.length_m for e in nav.edges) == pytest.approx(2.0)


def test_truth_is_the_heading_and_offset_of_the_right_fixes():
    loc, acfg = LocalizationConfig(), AliasingConfig()
    theta, off = 0.6, np.array([3.0, 0.2, -4.0])
    t_ma = fr.se3(fr.rot_y(theta), off)
    rs, labels = [], []
    for k in range(30):
        cam_a = fr.se3(fr.rot_y(0.1 * k), [2.0 * k, 1.5, 0.0])
        cam_m = t_ma @ cam_a
        rs.append(
            QueryResult(
                f"q{k}",
                "S2",
                k,
                5,
                [5],
                [Fix(5, 200, 0.5, fr.se3_inverse(cam_m)[:3].tolist())],
                T_A_Cgl=fr.cv_from_gl(cam_a).reshape(-1).tolist(),
            )
        )
        labels.append("right")
    truth = truth_alignments(rs, labels, loc, acfg)
    assert all(t is not None for t in truth)
    assert np.allclose(truth[10], t_ma, atol=1e-6)
    # A fix's pose comes back as T_{M<-C_cv}, raised by the floor lift.
    cam_m = t_ma @ fr.se3(fr.rot_y(0.3), [6.0, 1.5, 0.0])
    p = fix_pose(rs[3].fixes[0], 3.6)
    assert np.allclose(p[:3, :3], cam_m[:3, :3])
    assert np.allclose(p[:3, 3], cam_m[:3, 3] + [0.0, 3.6, 0.0])


def test_too_few_right_fixes_leave_the_truth_unknown():
    loc, acfg = LocalizationConfig(), AliasingConfig()
    rs = [
        QueryResult(
            "q",
            "S2",
            k,
            5,
            [5],
            [Fix(5, 200, 0.5, np.c_[np.eye(3), [-2.0 * k, 0, 0]].tolist())],
            T_A_Cgl=fr.se3(np.eye(3), [2.0 * k, 0, 0]).reshape(-1).tolist(),
        )
        for k in range(4)
    ]
    assert truth_alignments(rs, ["right"] * 4, loc, acfg) == [None] * 4


def test_the_reported_covariance_has_a_floor():
    cfg = BeliefReplayConfig()
    rows = [{"pos_err": np.zeros(3), "yaw_err": 0.0}] * 3
    cov = residual_cov(rows, cfg)
    assert math.sqrt(cov[0, 0]) == pytest.approx(cfg.min_pos_sd_m)
    assert math.degrees(math.sqrt(cov[5, 5])) == pytest.approx(cfg.min_rot_sd_deg)
    rows = [{"pos_err": np.array([0.3, 0.0, 0.4]), "yaw_err": math.radians(3)}]
    cov = residual_cov(rows, cfg)
    assert math.sqrt(cov[0, 0]) == pytest.approx(math.sqrt(0.25 / 3))
