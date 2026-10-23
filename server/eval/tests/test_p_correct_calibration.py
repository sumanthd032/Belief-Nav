"""ECE regression of the fix-correctness calibrator (rule 6, docs/07 §9,
E-09-05): real candidates of map v3 (fixtures/localization), fitted on one
held-out walk and tested on the other."""

import json

import numpy as np
import pytest

from beliefnav_api.localize.pipeline import FEATURES, PCorrect, phi
from beliefnav_core.calibration.calibrators import LogisticCalibrator
from beliefnav_core.calibration.intervals import wilson_interval
from beliefnav_core.calibration.metrics import ece, reliability_curve
from beliefnav_core.config import LocalizationConfig
from beliefnav_core.paths import fixtures_dir
from beliefnav_eval import localize_calib

# These rows give 0.021 (E-09-05, D-0154); the bound leaves room for solvers.
MAX_CV_ECE = 0.05
# Two folds of 10 bins: a 1% family-wise level, Bonferroni-corrected.
BIN_LEVEL = 1.0 - 0.01 / 20


@pytest.fixture(scope="module")
def rows():
    path = fixtures_dir() / "localization" / "p_correct_candidates.jsonl"
    out = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    for r in out:
        r["query"] = r["session"] + "/q"  # localize_calib splits folds by session
    return out


def test_cross_validated_ece_beats_the_prior(rows):
    res = localize_calib.fit(rows)
    held = res["held_out"]
    assert len(held["folds"]) == 2
    assert held["cv_ece"] <= MAX_CV_ECE
    assert held["cv_ece"] < held["prior_ece"]
    assert held["cv_brier"] < held["prior_brier"]


def test_reliability_of_each_fold(rows):
    """On the walk the calibrator did not see, every probability bin's mean
    prediction lies inside the Wilson interval of its observed rate."""
    l2 = LocalizationConfig().p_correct_l2
    for test_session in sorted({r["session"] for r in rows}):
        train = [r for r in rows if r["session"] != test_session]
        test = [r for r in rows if r["session"] == test_session]
        m = LogisticCalibrator.fit(
            np.array([phi(r) for r in train]),
            np.array([r["correct"] for r in train], float),
            l2=l2,
        )
        p = m.predict(np.array([phi(r) for r in test]))
        y = np.array([r["correct"] for r in test], float)
        curve = reliability_curve(p, y, 10, "quantile")
        assert ece(p, y) <= MAX_CV_ECE + 0.03
        for conf, acc, n in zip(
            curve.confidence, curve.frequency, curve.count, strict=True
        ):
            if n:
                lo, hi = wilson_interval(round(acc * n), int(n), BIN_LEVEL)
                assert lo - 1e-9 <= conf <= hi + 1e-9, (test_session, conf, acc, n)


def test_the_server_loads_the_fitted_calibrator(rows, tmp_path):
    res = localize_calib.fit(rows)
    path = tmp_path / "p_correct.json"
    path.write_text(json.dumps(res["p_correct"]))
    pc = PCorrect(LocalizationConfig(), path)
    assert pc.version == "logistic-v1"
    assert res["features"] == list(FEATURES)
    p = np.array([pc(r) for r in rows])
    y = np.array([r["correct"] for r in rows], float)
    assert ece(p, y) <= MAX_CV_ECE


def test_the_phone_prior_is_the_base_rate_of_the_fit(rows):
    """docs/07 §3.3: o_i compares p_correct with the base rate of the
    calibrator's training data, so the phone's prior must be that rate."""
    from beliefnav_core.config import MixtureConfig

    res = localize_calib.fit(rows)
    assert res["p_correct"]["prior_correct"] == pytest.approx(
        res["positives"] / res["n"]
    )
    assert MixtureConfig().fix_prior_correct == pytest.approx(
        res["p_correct"]["prior_correct"], abs=5e-4
    )
