"""Registration error (S10.7): the tag seen by the camera against the tag
the system predicts through the drawn alignment."""

import json

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_eval.registration import drawn_at, load_decisions, stats, view_error


def test_a_perfect_alignment_has_no_error_and_a_shift_shows_up():
    t_m_a = fr.se3(fr.rot_y(0.4), [3.0, 0.2, -1.0])
    t_a_c = fr.se3(fr.rot_y(-0.2), [1.0, 1.4, 2.0])
    t_c_tag = fr.se3(np.eye(3), [0.1, -0.2, 2.0])
    t_m_tag = t_m_a @ t_a_c @ t_c_tag
    assert view_error(t_c_tag, t_m_a, t_a_c, t_m_tag) == pytest.approx(0.0, abs=1e-9)
    shifted = fr.se3(np.eye(3), [0.3, 0.0, 0.0]) @ t_m_a
    assert view_error(t_c_tag, shifted, t_a_c, t_m_tag) == pytest.approx(0.3)


def test_decisions_give_the_drawn_alignment_only_while_committed(tmp_path):
    lines = [
        {"type": "decision", "t_ns": 0, "action": "INITIALIZE", "state": "AMBIGUOUS"},
        {
            "type": "decision",
            "t_ns": 1_000_000_000,
            "action": "GUIDE",
            "state": "COMMITTED",
            "render_T_M_A": {"tx": 1.0, "ty": 0.0, "tz": 0.0, "yaw": 0.0},
        },
        {"type": "belief", "t_ns": 1_200_000_000},
    ]
    p = tmp_path / "d.jsonl"
    p.write_text("".join(json.dumps(x) + "\n" for x in lines))
    ts, poses = load_decisions(p)
    assert ts == [0, 1_000_000_000]
    assert drawn_at(500_000_000, ts, poses, 1.0) is None
    assert drawn_at(1_500_000_000, ts, poses, 1.0)[0, 3] == pytest.approx(1.0)
    assert drawn_at(2_500_000_000, ts, poses, 1.0) is None  # too old
    assert drawn_at(-1, ts, poses, 1.0) is None


def test_stats():
    assert stats([]) == {"views": 0, "median_m": None, "p90_m": None}
    s = stats([0.1, 0.2, 0.3, 0.4, 1.0])
    assert s["median_m"] == pytest.approx(0.3) and s["views"] == 5
