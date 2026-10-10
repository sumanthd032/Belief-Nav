"""Calibration toolkit tests on simulated data with known answers."""

import json
import math

import numpy as np
import pytest
from scipy import stats
from scipy.special import expit, softmax

from beliefnav_core import calibration as cal
from beliefnav_core.calibration.plots import reliability_diagram

RNG = np.random.default_rng(20261011)


def miscalibrated(n: int, sharpen: float, rng):
    """True probability sigmoid(z); the model reports sigmoid(sharpen * z)."""
    z = rng.normal(0.0, 1.5, n)
    y = (rng.random(n) < expit(z)).astype(float)
    return expit(sharpen * z), y, expit(z)


# Metrics


def test_ece_known_answer():
    # Every prediction is 0.8 but only half are positive: ECE = 0.3.
    p = np.full(1000, 0.8)
    y = np.r_[np.ones(500), np.zeros(500)]
    assert cal.ece(p, y) == pytest.approx(0.3)
    curve = cal.reliability_curve(p, y)
    assert curve.count.sum() == 1000
    assert cal.ece(np.ones(10), np.ones(10)) == 0.0


def test_ece_of_a_calibrated_model_is_small():
    _, y, p_true = miscalibrated(50_000, 1.0, RNG)
    assert cal.ece(p_true, y) < 0.01
    assert cal.ece(p_true, y, strategy="quantile") < 0.01


def test_top_label_ece_and_scores():
    probs = np.array([[0.9, 0.1], [0.6, 0.4], [0.2, 0.8]])
    labels = np.array([0, 1, 1])
    # Confidences 0.9, 0.6, 0.8 with correctness 1, 0, 1, all in separate bins.
    assert cal.top_label_ece(probs, labels) == pytest.approx((0.1 + 0.6 + 0.2) / 3)
    assert cal.brier([1.0, 0.0], [1, 0]) == 0.0
    assert cal.log_loss([0.5, 0.5], [1, 0]) == pytest.approx(math.log(2.0))


def test_reliability_diagram_renders(tmp_path):
    p, y, _ = miscalibrated(2000, 3.0, RNG)
    fig = reliability_diagram(cal.reliability_curve(p, y), "overconfident")
    out = tmp_path / "reliability.png"
    fig.savefig(out)
    assert out.stat().st_size > 1000


# Calibrators


def test_isotonic_fixes_a_known_miscalibration():
    """Acceptance test of S1.7: raw ECE is large; after isotonic calibration on a
    separate split, ECE on held-out data is below 0.02."""
    p_cal, y_cal, _ = miscalibrated(20_000, 3.0, RNG)
    p_test, y_test, _ = miscalibrated(20_000, 3.0, RNG)
    assert cal.ece(p_test, y_test) > 0.08
    iso = cal.IsotonicCalibrator.fit(p_cal, y_cal)
    assert cal.ece(iso.predict(p_test), y_test) < 0.02
    assert np.all(np.diff(iso.y) >= 0.0)


def test_logistic_recovers_a_known_model():
    """The fit equals the maximum-likelihood solution (checked against plain
    Newton iterations) and recovers the true model within 4 standard errors."""
    n = 40_000
    x = RNG.normal(size=(n, 3)) * [1.0, 2.0, 0.5] + [0.0, 1.0, -2.0]
    true_w, true_b = np.array([1.5, -0.5, 2.0]), 0.3
    y = (RNG.random(n) < expit(x @ true_w + true_b)).astype(float)
    model = cal.LogisticCalibrator.fit(x, y, l2=0.0)
    # Map coefficients back from standardised features.
    w = np.asarray(model.coef) / np.asarray(model.scale)
    b = model.intercept - np.sum(w * np.asarray(model.mean))
    design = np.c_[x, np.ones(n)]
    beta = np.zeros(4)
    for _ in range(30):
        p = expit(design @ beta)
        hessian = design.T @ (design * (p * (1 - p))[:, None])
        beta += np.linalg.solve(hessian, design.T @ (y - p))
    se = np.sqrt(np.diag(np.linalg.inv(hessian)))
    assert np.allclose(np.r_[w, b], beta, atol=2e-3)
    assert np.all(np.abs(beta - np.r_[true_w, true_b]) < 4 * se)
    assert cal.ece(model.predict(x), y) < 0.015


def test_platt_scaling_fixes_overconfidence():
    p_cal, y_cal, _ = miscalibrated(20_000, 3.0, RNG)
    p_test, y_test, _ = miscalibrated(20_000, 3.0, RNG)
    logit = np.log(p_cal / (1 - p_cal))
    platt = cal.LogisticCalibrator.fit(logit, y_cal)
    out = platt.predict(np.log(p_test / (1 - p_test)))
    assert cal.ece(out, y_test) < 0.02


def test_temperature_recovers_the_sharpening():
    p, y, _ = miscalibrated(40_000, 3.0, RNG)
    ts = cal.TemperatureScaling.fit_binary(p, y)
    assert ts.t == pytest.approx(3.0, rel=0.06)
    assert cal.ece(ts.predict_binary(p), y) < 0.015


def test_temperature_multiclass():
    """Logits made too sharp by a factor 2.5; labels drawn from the true softmax."""
    n, k, t_true = 30_000, 4, 2.5
    base = RNG.normal(0.0, 1.0, (n, k))
    cdf = np.cumsum(softmax(base, axis=1), axis=1)
    labels = (RNG.random(n)[:, None] > cdf).sum(axis=1)
    ts = cal.TemperatureScaling.fit_multiclass(base * t_true, labels)
    assert ts.t == pytest.approx(t_true, rel=0.08)
    fixed = ts.predict_multiclass(base * t_true)
    assert cal.top_label_ece(fixed, labels) < 0.02


@pytest.mark.parametrize("kind", ["logistic", "isotonic", "temperature"])
def test_calibrators_round_trip_through_json(kind):
    p, y, _ = miscalibrated(2000, 2.0, RNG)
    model = {
        "logistic": lambda: cal.LogisticCalibrator.fit(p, y),
        "isotonic": lambda: cal.IsotonicCalibrator.fit(p, y),
        "temperature": lambda: cal.TemperatureScaling.fit_binary(p, y),
    }[kind]()
    back = cal.calibrator_from_dict(json.loads(json.dumps(model.to_dict())))
    assert back == model


def test_labels_must_be_binary():
    with pytest.raises(ValueError, match="0 or 1"):
        cal.IsotonicCalibrator.fit([0.1, 0.2], [0, 2])


# NEES


def test_nees_of_a_consistent_estimator():
    n, d = 5000, 4
    cov = np.diag([0.04, 0.01, 0.04, 0.003])
    errors = RNG.multivariate_normal(np.zeros(d), cov, n)
    covs = np.broadcast_to(cov, (n, d, d))
    v = cal.nees(errors, covs)
    check = cal.nees_consistency(v, d)
    assert check.consistent
    assert check.mean == pytest.approx(d, rel=0.05)


def test_nees_detects_and_fits_overconfidence():
    """Covariances four times too small: mean NEES near 16, inflation near 4."""
    n, d = 5000, 4
    cov = np.diag([0.04, 0.01, 0.04, 0.003])
    errors = RNG.multivariate_normal(np.zeros(d), cov, n)
    v = cal.nees(errors, np.broadcast_to(cov / 4.0, (n, d, d)))
    assert not cal.nees_consistency(v, d).consistent
    k = cal.covariance_inflation(v, d)
    assert k == pytest.approx(4.0, rel=0.05)
    assert cal.nees_consistency(
        cal.nees(errors, np.broadcast_to(cov / 4.0 * k, (n, d, d))), d
    ).consistent


# Intervals


def test_wilson_known_values():
    lo, hi = cal.wilson_interval(8, 10)
    assert lo == pytest.approx(0.4902, abs=1e-4)
    assert hi == pytest.approx(0.9433, abs=1e-4)
    lo, hi = cal.wilson_interval(0, 10)
    assert lo == 0.0
    assert hi == pytest.approx(0.2775, abs=1e-4)


def test_wilson_and_clopper_pearson_coverage():
    """Coverage over repeated draws, for a rate near a typical wrong-commit rate."""
    n, p, reps = 400, 0.03, 4000
    k = RNG.binomial(n, p, reps)
    wilson = np.array([cal.wilson_interval(int(x), n) for x in k])
    cp = np.array([cal.clopper_pearson(int(x), n) for x in k])
    cover_w = np.mean((wilson[:, 0] <= p) & (p <= wilson[:, 1]))
    cover_cp = np.mean((cp[:, 0] <= p) & (p <= cp[:, 1]))
    assert 0.92 <= cover_w <= 0.98
    assert cover_cp >= 0.95


def test_bootstrap_interval_coverage():
    hits = 0
    reps = 200
    for i in range(reps):
        sample = RNG.normal(5.0, 2.0, 60)
        lo, hi = cal.bootstrap_interval(
            sample, n_resamples=500, method="percentile", seed=i
        )
        hits += lo <= 5.0 <= hi
    assert 0.88 <= hits / reps <= 0.99


# Conformal quantiles


def test_conformal_ranks_known_answers():
    scores = np.arange(1.0, 10.0)  # 9 scores
    assert cal.split_conformal_rank(9, 0.2) == 8
    assert cal.split_conformal_quantile(scores, 0.2) == 8.0
    # Binom(9, 0.8): P(X <= 8) = 0.866 < 0.9, so k = 10 > n: no finite threshold.
    assert cal.pac_conformal_rank(9, 0.2, 0.1) == 10
    assert cal.pac_conformal_quantile(scores, 0.2, 0.1) == math.inf
    assert cal.pac_conformal_rank(300, 0.1, 0.1) > cal.split_conformal_rank(300, 0.1)


def test_pac_quantile_meets_coverage_in_repeated_draws():
    """Acceptance test of S1.7. With uniform scores the coverage of a threshold
    equals the threshold, so every calibration draw gives its exact coverage.
    The marginal quantile falls below 1 - alpha in a large share of draws; the
    PAC quantile does so in at most delta of them."""
    n, alpha, delta, draws = 300, 0.1, 0.1, 4000
    scores = np.sort(RNG.random((draws, n)), axis=1)
    k_marg = cal.split_conformal_rank(n, alpha)
    k_pac = cal.pac_conformal_rank(n, alpha, delta)
    cover_marg = scores[:, k_marg - 1]
    cover_pac = scores[:, k_pac - 1]
    assert cover_marg.mean() >= 1 - alpha - 0.002
    assert np.mean(cover_marg < 1 - alpha) > 0.3
    slack = 3 * math.sqrt(delta * (1 - delta) / draws)
    assert np.mean(cover_pac < 1 - alpha) <= delta + slack
    # And it matches the exact Beta law of the coverage.
    exact = stats.beta.cdf(1 - alpha, k_pac, n + 1 - k_pac)
    assert np.mean(cover_pac < 1 - alpha) == pytest.approx(exact, abs=slack)


# Learn-then-Test


def test_pvalues_known_answers():
    assert cal.binomial_pvalue(0, 100, 0.05) == pytest.approx(0.95**100)
    assert cal.hoeffding_bentkus_pvalue(0.2, 100, 0.1) == 1.0
    p_small = cal.hoeffding_bentkus_pvalue(0.02, 500, 0.1)
    p_large = cal.hoeffding_bentkus_pvalue(0.02, 2000, 0.1)
    assert p_large < p_small < 0.01


def test_fixed_sequence_and_bonferroni():
    p = np.array([0.001, 0.01, 0.2, 0.001])
    assert cal.fixed_sequence(p, [0, 1, 2, 3], 0.05) == [0, 1]
    assert cal.bonferroni(p, 0.05) == [0, 1, 3]


@pytest.mark.parametrize("method", ["fixed_sequence", "bonferroni"])
@pytest.mark.parametrize("pvalue", ["binomial", "hoeffding_bentkus"])
def test_ltt_controls_family_wise_error(method, pvalue):
    """Thresholds ordered from conservative to aggressive with known risks.
    Certifying any threshold whose true risk exceeds alpha must happen in at
    most delta of repeated calibration draws, and safe ones get certified."""
    alpha, delta, n, reps = 0.05, 0.1, 800, 300
    risks = np.linspace(0.005, 0.12, 24)
    unsafe = risks > alpha
    errors, certified_any = 0, 0
    for _ in range(reps):
        losses = (RNG.random((len(risks), n)) < risks[:, None]).astype(float)
        res = cal.learn_then_test(losses, alpha, delta, method=method, pvalue=pvalue)
        errors += bool(np.any(unsafe[res.certified]))
        certified_any += len(res.certified) > 0
    assert errors / reps <= delta + 3 * math.sqrt(delta * (1 - delta) / reps)
    assert certified_any / reps > 0.9


def test_ltt_rejects_non_binary_losses_for_binomial():
    with pytest.raises(ValueError, match="0/1"):
        cal.learn_then_test(np.full((2, 10), 0.5), 0.1, 0.1)
