import numpy as np

from beliefnav_eval import runs
from beliefnav_eval.rq2 import episodes_wrong_floor
from beliefnav_eval.rq4 import mrr, pooled
from beliefnav_eval.tables import pct, table
from beliefnav_need.conformal import MondrianThresholds


def tick(t, committed, floor_ok=True, w=0.99):
    return runs.Tick(
        t_s=t,
        committed=committed,
        wmax=w,
        entropy=0.0,
        best_floor=5,
        true_floor=5,
        error_m=0.1,
        action=None,
        state=None,
        vertical_error_m=0.0 if floor_ok else 3.7,
    )


def test_wrong_floor_episodes_count_runs_of_ticks():
    r = runs.SessionResult("s")
    r.ticks = [
        tick(0, True, False),
        tick(1, True, False),
        tick(2, True),
        tick(3, True, False),
        tick(4, False, False),
    ]
    assert episodes_wrong_floor(r, 0.97) == 2
    assert episodes_wrong_floor(r, 0.995) == 0  # weight 0.99 is under tau


def test_mrr_and_the_pooled_threshold():
    assert mrr(np.array([0.9, 0.5, 0.7]), np.array([False, False, True])) == 0.5
    assert mrr(np.array([0.9]), np.array([False])) == 0.0
    th = MondrianThresholds(0.1, 0.1, {"basic": 0.3}, {"basic": 40}, 0.6)
    assert pooled(th).threshold("basic") == 0.6


def test_markdown_tables():
    assert table(["a", "b"], [[1, pct(0.5)]]) == "| a | b |\n|---|---|\n| 1 | 50.0% |"
