import math

import numpy as np
import pytest

from beliefnav_core.config import ReconstructionConfig
from beliefnav_map import layout


def corridors():
    """An L of corridors, not symmetric, sampled every metre."""
    a = np.c_[np.arange(0, 40.0), np.zeros(40)]
    b = np.c_[np.zeros(25), np.arange(1, 26.0)]
    c = np.c_[np.full(15, 20.0), np.arange(1, 16.0)]
    return np.vstack([a, b, c])


def test_candidates_recover_a_turned_and_shifted_copy():
    ref = corridors()
    rot = layout.rotation_2d(math.radians(57.0))
    path = (ref - [5.0, 3.0]) @ rot.T + [100.0, -40.0]
    cfg = ReconstructionConfig(layout_shift_range_m=12.0, layout_rot_step_deg=10.0)
    cands = layout.candidates(path, ref, cfg)
    assert cands[0].share > 0.95
    assert cands[0].apply(path) == pytest.approx(ref, abs=0.3)


def test_to_4x4_moves_xz_like_the_2d_candidate():
    cand = layout.Candidate(layout.rotation_2d(0.7), np.array([3.0, -2.0]), 1.0, 0.0)
    m = layout.to_4x4(cand, 3.57)
    p = np.array([1.0, 1.4, 2.0])
    q = m[:3, :3] @ p + m[:3, 3]
    assert q[[0, 2]] == pytest.approx(cand.apply(p[[0, 2]])[0])
    assert q[1] == pytest.approx(1.4 + 3.57)
    assert np.linalg.det(m[:3, :3]) == pytest.approx(1.0)
