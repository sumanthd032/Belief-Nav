import numpy as np

from beliefnav_eval.field_calib import (
    FieldCalibConfig,
    blocks,
    floor_report,
    ltt_report,
    map_truth_ticks,
    p_correct_report,
)
from beliefnav_eval.runs import Tick


def tick(t_s, committed=True, wmax=0.99, error_m=0.1, floor=5, comps=None):
    return Tick(
        t_s=t_s,
        committed=committed,
        wmax=wmax,
        entropy=0.0,
        best_floor=floor,
        true_floor=5,
        error_m=error_m,
        action=None,
        state=None,
        vertical_error_m=0.0 if floor == 5 else 3.7,
        components=comps or [(floor, 1.0)],
    )


def test_only_ticks_after_a_map_truth_query_count():
    ticks = [tick(t) for t in (0.5, 1.0, 2.0, 3.5, 5.0)]
    kept = map_truth_ticks(ticks, [0.0, 1.5, 3.0], [False, True, False])
    assert [t.t_s for t in kept] == [2.0]


def test_blocks_split_a_walk_by_time():
    ticks = [tick(t) for t in (0.0, 10.0, 31.0, 95.0)]
    assert [len(b) for b in blocks(ticks, 30.0)] == [2, 1, 1]


def test_ltt_needs_enough_blocks_even_without_loss():
    cfg = FieldCalibConfig()
    few = {"w": [tick(30.0 * k) for k in range(28)]}
    rep = ltt_report(few, cfg)
    assert rep["certified"] == [] and rep["blocks_needed_at_zero_loss"] == 230
    many = {"w": [tick(30.0 * k) for k in range(230)]}
    assert ltt_report(many, cfg)["certified"][0] == 0.999
    # Wrong ticks at weight 0.99 in every block: only the taus above it,
    # where those ticks do not count as committed, are certified.
    bad = {"w": [tick(30.0 * k, error_m=9.0) for k in range(230)]}
    assert ltt_report(bad, cfg)["certified"] == [0.999, 0.995]


def test_held_out_platt_corrects_an_underconfident_walk():
    rng = np.random.default_rng(0)
    rows = []
    for w in ("a", "b", "c"):
        for _ in range(200):
            y = bool(rng.random() < 0.95)
            rows.append({"session": w, "p": 0.75, "y": y})
    rep = p_correct_report(rows, FieldCalibConfig())
    a = rep["walks"]["a"]
    assert a["ece"] > 0.15 and a["held_out_platt"]["ece"] < 0.05


def test_floor_report_counts_wrong_top_floors():
    ticks = [
        tick(1.0, comps=[(5, 0.9), (6, 0.1)]),
        tick(2.0, comps=[(6, 0.8), (5, 0.2)]),
    ]
    rep = floor_report(ticks, FieldCalibConfig())
    assert rep["floors"] == [5, 6] and rep["wrong_top_floor_ticks"] == 1
