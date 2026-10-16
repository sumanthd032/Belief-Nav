"""The S6.4 doppelganger variant's scoring; the classifier itself needs the GPU
and the weights, so only the gate and the counting are tested."""

import numpy as np
import pytest

from beliefnav_core.config import AliasingConfig
from beliefnav_eval.doppelganger import auroc, outcome, table
from beliefnav_map.aliasing import Fix


def row(floor, inliers, y, p):
    return {"fix": Fix(floor, inliers, 0.5), "y": y, "p_same": p}


def test_auroc_ranks_right_fixes_above_wrong_ones():
    y = np.array([1, 1, 0, 0])
    assert auroc(np.array([0.9, 0.8, 0.2, 0.1]), y) == 1.0
    assert auroc(np.array([0.1, 0.2, 0.8, 0.9]), y) == 0.0
    assert auroc(np.array([0.5, 0.5, 0.5, 0.5]), y) == 0.5
    assert np.isnan(auroc(np.array([0.5]), np.array([1])))


def test_the_fix_with_most_inliers_decides_the_outcome():
    assert outcome([], 5) == "none"
    assert outcome([row(5, 50, 1.0, 0.9), row(6, 80, 0.0, 0.2)], 5) == "wrong_floor"
    assert outcome([row(5, 90, 0.0, 0.9)], 5) == "wrong_place"
    assert outcome([row(5, 90, None, 0.9)], 5) == "unknown"


def test_the_gate_drops_look_alikes_before_choosing():
    cfg = AliasingConfig(bootstrap_samples=50)
    queries = [
        [row(5, 50, 1.0, 0.9), row(6, 80, 0.0, 0.2)],  # wrong floor, then right
        [row(5, 90, 0.0, 0.3)],  # wrong place, then none
        [row(5, 70, 1.0, 0.95)],  # right either way
        [row(5, 60, None, 0.9)],  # no truth: left out
    ]
    floors = [5, 5, 5, 5]
    plain = table(queries, floors, cfg)
    assert plain["queries_with_truth"] == 3
    assert plain["localized"] == 1.0
    assert plain["misleading"]["count"] == 2
    assert plain["misleading"]["rate"] == pytest.approx(2 / 3)
    gated = table(queries, floors, cfg, lambda r: r["p_same"] >= 0.8)
    assert gated["localized"] == pytest.approx(2 / 3)
    assert gated["misleading"]["count"] == 0
    assert gated["wrong_floor"]["rate"] == 0.0
