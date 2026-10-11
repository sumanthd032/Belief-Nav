from functools import cache

import numpy as np
import pytest

from beliefnav_core.config import NeedConfig
from beliefnav_need.certify import Theta, certify, is_bad, losses, replay
from beliefnav_need.distances import Distances
from beliefnav_need.search import fit_thresholds
from beliefnav_need.verify import SearchOutcome
from beliefnav_sim.need_sessions import (
    NeedSessionConfig,
    replay_items,
    verifier_calibrations,
)

CFG = NeedConfig()
SIM = NeedSessionConfig()
TAUS = (0.3, 0.5, 0.7)


@pytest.fixture(scope="module")
def items(pipe, world, needs):
    held = [n for n in needs if n.split != "train"]
    np.random.default_rng(4).shuffle(held)
    dist = Distances(world.nav, step_free=False)
    return replay_items(world, pipe, held[:1800], dist, CFG, SIM, seed=9)


@pytest.fixture(scope="module")
def setup(items):
    cal1 = items[:700]

    @cache
    def thresholds(lam, level):
        return fit_thresholds(cal1, lam, level, CFG)

    return thresholds, verifier_calibrations(TAUS, SIM, seed=9)


def test_bad_outcomes():
    def out(end):
        return SearchOutcome(end, 0.0, 1, 0, None)

    assert is_bad(out("false_accept"), True)
    assert is_bad(out("false_accept"), False)
    assert is_bad(out("help_desk"), True)
    assert not is_bad(out("help_desk"), False), "nothing could satisfy it"
    assert not is_bad(out("satisfied"), True)


def test_larger_sets_and_stricter_verifiers_are_safer(items, setup):
    thresholds, calibs = setup
    grid = [Theta(0.0, level, tau) for level in (0.05, 0.3) for tau in (0.3, 0.7)]
    bad, _ = losses(items[700:1100], grid, thresholds, calibs, CFG)
    risk = dict(zip(grid, bad.mean(axis=1), strict=True))
    assert risk[Theta(0.0, 0.05, 0.7)] <= risk[Theta(0.0, 0.3, 0.7)] + 0.01
    assert risk[Theta(0.0, 0.05, 0.7)] <= risk[Theta(0.0, 0.05, 0.3)] + 0.01


def test_certified_settings_hold_on_fresh_needs(items, setup):
    thresholds, calibs = setup
    grid = [
        Theta(lam, level, tau)
        for lam in (0.0, 0.5)
        for level in (0.05, 0.1, 0.2)
        for tau in TAUS
    ]
    cert = certify(items[700:1100], items[1100:1500], grid, thresholds, calibs, CFG)
    assert cert.certified, "something is certifiable at alpha_out"
    assert cert.chosen is not None
    fresh = items[1500:]
    for i in cert.certified:
        theta = grid[i]
        th = thresholds(theta.lam, theta.level)
        risk = np.mean(
            [replay(x, theta, th, calibs[theta.tau_v], CFG).bad for x in fresh]
        )
        # Fresh needs: allow two binomial standard errors of sampling noise.
        se = np.sqrt(CFG.alpha_out * (1 - CFG.alpha_out) / len(fresh))
        assert risk <= CFG.alpha_out + 2 * se, theta
