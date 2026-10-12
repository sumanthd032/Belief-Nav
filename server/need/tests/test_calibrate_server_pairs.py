"""The calibrator on real server-model pairs (E-05-08, phrasing split).

The pairs are the resident model's log-odds, retrieval similarity, overlap
and name share for 240 training and 240 test needs of D-0084. With the Step 3
calibrator the name-found pairs were ranked backwards (D-0087); the fix of
D-0092 must keep the model's own ranking and calibrate at least as well.
"""

import numpy as np
import pytest

from beliefnav_core.calibration import metrics
from beliefnav_core.config import NeedConfig
from beliefnav_core.paths import repo_root
from beliefnav_need.calibrate import EPS, ScoreCalibrator


def auroc(s, y):
    pos, neg = s[y], s[~y]
    return float(
        (pos[:, None] > neg[None, :]).mean()
        + 0.5 * (pos[:, None] == neg[None, :]).mean()
    )


@pytest.fixture(scope="module")
def pairs():
    d = np.load(repo_root() / "fixtures/need/e05_08_phrasing_pairs.npz")
    return {k: d[k] for k in d}


def legacy_rows(x):
    """The Step 3 feature: log-odds of P(Yes) clipped to [EPS, 1 - EPS]."""
    out = x.copy()
    bound = np.log((1.0 - EPS) / EPS)
    out[:, 0] = np.clip(out[:, 0], -bound, bound)
    return out


def test_step3_calibrator_inverts_the_name_found_ranking(pairs):
    cal = ScoreCalibrator.fit(legacy_rows(pairs["train_x"]), pairs["train_y"])
    x, y = legacy_rows(pairs["test_x"]), pairs["test_y"]
    named = x[:, 3] > 0
    assert auroc(cal.predict(x)[named], y[named]) < 0.5


def test_fixed_calibrator_keeps_the_model_ranking(pairs):
    cal = ScoreCalibrator.fit(
        pairs["train_x"], pairs["train_y"], pairs["train_g"], NeedConfig()
    )
    x, y = pairs["test_x"], pairs["test_y"]
    p = cal.predict(x)
    named = x[:, 3] > 0
    raw_named = auroc(x[named, 0], y[named])
    assert auroc(p[named], y[named]) >= raw_named - 0.02
    assert auroc(p[named], y[named]) > 0.8
    assert auroc(p, y) >= auroc(x[:, 0], y) - 0.005


def test_fixed_calibrator_is_better_calibrated(pairs):
    y = pairs["test_y"].astype(float)
    old = ScoreCalibrator.fit(legacy_rows(pairs["train_x"]), pairs["train_y"])
    new = ScoreCalibrator.fit(
        pairs["train_x"], pairs["train_y"], pairs["train_g"], NeedConfig()
    )
    ece_old = metrics.ece(old.predict(legacy_rows(pairs["test_x"])), y)
    ece_new = metrics.ece(new.predict(pairs["test_x"]), y)
    assert ece_new < ece_old
    # Under the phrasing shift calibration is not yet good enough to stop
    # here (D-0092, NeedQA D-0060); this bound only guards against a regression.
    assert ece_new < 0.07
