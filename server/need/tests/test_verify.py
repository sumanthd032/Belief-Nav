import numpy as np
import pytest
from scipy import stats

from beliefnav_core.config import NeedConfig
from beliefnav_need.search import SearchProblem
from beliefnav_need.verify import VerifierCalibration, run_search

CFG = NeedConfig()


def problem(p, xs, exclusive=False, help_x=100.0):
    """Places on a line; the start is at 0 and the help desk at ``help_x``."""
    xs = np.asarray(xs, dtype=float)
    d = np.abs(np.subtract.outer(xs, xs))
    fail = np.abs(xs - help_x) + CFG.fallback_penalty_m
    return SearchProblem(
        scored=None,
        p=np.asarray(p, dtype=float),
        d0=np.abs(xs),
        d=d,
        fail0=help_x + CFG.fallback_penalty_m,
        fail=fail,
        exclusive=exclusive,
        named_rooms=tuple(range(len(xs))) if exclusive else (),
        places=(),
    )


def run(prob, truth, verifier, calib, **kw):
    return run_search(
        prob,
        np.arange(len(prob.p)),
        truth,
        prob.d0,
        prob.fail0,
        verifier,
        calib,
        CFG,
        **kw,
    )


def test_fit_recovers_the_confusion_matrix():
    rng = np.random.default_rng(0)
    sat = rng.random(20000) < 0.5
    p_yes = np.where(sat, rng.beta(5, 1.5, sat.size), rng.beta(1.5, 5, sat.size))
    c = VerifierCalibration.fit(p_yes, sat, tau=0.5)
    assert c.sensitivity == pytest.approx(1 - stats.beta(5, 1.5).cdf(0.5), abs=0.01)
    assert c.specificity == pytest.approx(stats.beta(1.5, 5).cdf(0.5), abs=0.01)


def test_posterior_is_bayes_rule():
    c = VerifierCalibration(0.5, sensitivity=0.9, specificity=0.8)
    assert c.posterior(0.5, True) == pytest.approx(0.45 / (0.45 + 0.1))
    assert c.posterior(0.5, False) == pytest.approx(0.05 / (0.05 + 0.4))
    assert c.posterior(0.3, False) < 0.3 < c.posterior(0.3, True)


PERFECT = VerifierCalibration(0.5, 0.999, 0.999)


def perfect(c, sat):
    return 1.0 if sat else 0.0


def test_perfect_verifier_finds_the_satisfying_place():
    prob = problem([0.6, 0.6, 0.6], [10, 20, 30])
    out = run(prob, [False, False, True], perfect, PERFECT)
    assert out.end == "satisfied"
    assert out.stopped_at == 2
    assert out.visits == 3
    assert out.walked_m == pytest.approx(30.0)


def test_exhausted_set_ends_at_the_help_desk():
    prob = problem([0.6, 0.6], [10, 20], help_x=100.0)
    out = run(prob, [False, False], perfect, PERFECT)
    assert out.end == "help_desk"
    assert out.walked_m == pytest.approx(20 + 80)


def test_noisy_verifier_false_accepts_at_its_false_positive_rate():
    rng = np.random.default_rng(1)
    calib = VerifierCalibration(0.5, 0.85, 0.85)

    def noisy(c, sat):
        return float(rng.random() < (0.85 if sat else 0.15))

    prob = problem([0.5], [10])
    ends = [run(prob, [False], noisy, calib).end for _ in range(4000)]
    assert np.mean([e == "false_accept" for e in ends]) == pytest.approx(0.15, abs=0.02)
    safe = [
        run(prob, [False], noisy, calib, confirm_on_arrival=True).end
        for _ in range(200)
    ]
    assert "false_accept" not in safe


def test_doubtful_no_is_settled_by_the_user():
    weak = VerifierCalibration(0.5, sensitivity=0.6, specificity=0.6)
    prob = problem([0.9], [10])
    out = run(prob, [True], lambda c, sat: 0.0, weak)
    assert out.end == "satisfied"
    assert out.user_checks == 1


def test_named_rooms_are_checked_by_the_user_nearest_first():
    prob = problem([1 / 3] * 3, [10, 40, 25], exclusive=True)
    out = run(prob, [False, True, False], perfect, PERFECT)
    assert out.end == "satisfied"
    assert out.stopped_at == 1
    assert out.visits == 3
    assert out.walked_m == pytest.approx(10 + 15 + 15)


def test_greedy_baseline_replays_in_rule_order():
    prob = problem([0.9, 0.1, 0.5], [30, 10, 20])
    out = run(prob, [True, False, False], perfect, PERFECT, rule="nearest")
    assert out.end == "satisfied"
    assert out.visits == 3
    assert out.walked_m == pytest.approx(30.0)
    first = run(prob, [True, False, False], perfect, PERFECT, rule="probability")
    assert first.visits == 1
