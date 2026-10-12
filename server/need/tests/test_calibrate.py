import math

import numpy as np
import pytest

from beliefnav_core.config import NeedConfig, ScoreFeature
from beliefnav_need.calibrate import EPS, ScoreCalibrator, _holdout_mask, features
from beliefnav_need.model import sigmoid
from beliefnav_need.stub import StubModel
from beliefnav_need.vllm import logodds

LEGACY = NeedConfig(
    score_feature=ScoreFeature.CLIPPED_PROBABILITY, calibrator_selection=False
)


def lp(token, logprob):
    return {"token": token, "logprob": logprob}


def test_sigmoid_is_stable_far_from_zero():
    out = sigmoid(np.array([-800.0, -30.0, 0.0, 30.0, 800.0]))
    assert np.all(np.isfinite(out))
    assert out[0] == 0.0 and out[2] == 0.5 and out[4] == 1.0
    assert out[3] < 1.0  # 1 - 9e-14 still differs from 1


def test_stub_score_is_the_sigmoid_of_its_logodds(world):
    from beliefnav_need.cards import cards

    places = cards(world.scene)[:20]
    m = StubModel()
    lo = m.logodds("where can I print", places)
    assert m.score("where can I print", places) == pytest.approx(sigmoid(lo))


def test_vllm_logodds_keep_confidence_beyond_the_old_clip():
    lo = logodds([lp("Yes", -1e-13), lp("No", -30.0), lp("Maybe", -31.0)])
    assert lo == pytest.approx(30.0, abs=1e-6)
    # The Step 3 feature clips this at log((1 - EPS) / EPS), about 13.8.
    assert lo > math.log((1 - EPS) / EPS)


def test_vllm_logodds_sum_variants_in_log_space():
    lo = logodds(
        [lp("Yes", math.log(0.3)), lp(" yes", math.log(0.1)), lp("No", math.log(0.4))]
    )
    assert lo == pytest.approx(0.0, abs=1e-12)


def test_vllm_logodds_floor_a_missing_answer():
    lo = logodds([lp("Yes", math.log(0.9)), lp("The", math.log(0.01))])
    assert lo == pytest.approx(math.log(0.9) - math.log(0.01))


def test_features_use_unclipped_logodds_when_given():
    s = np.array([1 - 1e-12, 1 - 1e-9])
    lo = np.log(s) - np.log1p(-s)
    legacy = features(s, [0, 0], [0, 0], [0, 0])
    new = features(s, [0, 0], [0, 0], [0, 0], lo)
    assert legacy[0, 0] == legacy[1, 0]  # tied at the clip
    assert new[0, 0] > new[1, 0]


def synthetic(n_needs, per_need, named_needs, rng, sim_weight=0.0):
    """Pairs whose log-odds carry the signal; similarity adds ``sim_weight``."""
    xs, ys, gs = [], [], []
    for k in range(n_needs):
        y = rng.random(per_need) < 0.25
        lo = np.where(y, 4.0, -4.0) + rng.normal(0, 3.0, per_need)
        sim = rng.random(per_need) + sim_weight * y
        ov = rng.random(per_need) * 0.1
        share = np.zeros(per_need)
        if k < named_needs:
            share[0] = 1.0
        xs.append(np.column_stack([lo, sim, ov, share]))
        ys.append(y)
        gs.append(np.full(per_need, k))
    return np.vstack(xs), np.concatenate(ys).astype(float), np.concatenate(gs)


def test_legacy_fit_is_the_step3_fused_model():
    rng = np.random.default_rng(0)
    x, y, g = synthetic(60, 20, 30, rng)
    a = ScoreCalibrator.fit(x, y)
    b = ScoreCalibrator.fit(x, y, g, LEGACY)
    assert a.other_choice == b.other_choice == "fused"
    assert a.predict(x) == pytest.approx(b.predict(x))


def test_selection_keeps_the_fused_model_when_it_helps():
    rng = np.random.default_rng(1)
    x, y, g = synthetic(400, 20, 0, rng, sim_weight=2.0)
    cal = ScoreCalibrator.fit(x, y, g, NeedConfig())
    assert cal.other_choice == "fused"


def test_few_name_found_pairs_use_the_pooled_model():
    rng = np.random.default_rng(2)
    x, y, g = synthetic(300, 20, 50, rng)
    cal = ScoreCalibrator.fit(x, y, g, NeedConfig(min_named_pairs=200))
    assert cal.named_choice == "pooled"
    assert cal.named_columns == (0,)
    assert cal.selection["named"]["pairs"] == 50


def test_holdout_keeps_each_need_on_one_side():
    g = np.repeat(np.arange(50), 7)
    held = _holdout_mask(g, 0.3, 11)
    for k in range(50):
        assert len(set(held[g == k])) == 1
    assert 10 <= len(np.unique(g[held])) <= 20
