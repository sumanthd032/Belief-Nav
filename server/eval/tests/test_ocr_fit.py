from beliefnav_eval.ocr_fit import fit


def test_fit_counts_per_attempt_and_plate_text():
    rows = [
        # Two texts in view, one read: one miss of two.
        {
            "visible_keys": ["CR401", "LAB1"],
            "map_keys": 10,
            "reads": [{"text": "CR 401", "keys": ["CR401"]}],
        },
        # Nothing in view, a read of a plate elsewhere: one report of ten.
        {
            "visible_keys": [],
            "map_keys": 10,
            "reads": [{"text": "LAB 1", "keys": ["LAB1"]}],
        },
        # An empty attempt with one text in view: a miss.
        {"visible_keys": ["CR401"], "map_keys": 10, "reads": []},
    ]
    d = fit(rows, 1.96)
    assert (d["eps_read"]["k"], d["eps_read"]["n"]) == (2, 3)
    assert (d["eps_mis"]["k"], d["eps_mis"]["n"]) == (1, 8 + 10 + 9)
    assert d["attempts"] == 3 and d["attempts_with_reads"] == 2 and d["reads"] == 2
    lo, hi = d["eps_read"]["ci"]
    assert lo < 2 / 3 < hi
