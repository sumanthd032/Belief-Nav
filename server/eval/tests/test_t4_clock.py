import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.schemas import capture
from beliefnav_eval.t4_clock import (
    BOOTTIME,
    MONOTONIC,
    T4Config,
    arcore_clock,
    arcore_speed,
    best_lag,
)


def _profile(t_s: np.ndarray) -> np.ndarray:
    """Yaw rate of a phone turned back and forth irregularly (rad/s)."""
    return 1.2 * np.sin(2.1 * t_s) + 0.6 * np.sin(5.3 * t_s + 0.4) + 0.3


@pytest.mark.parametrize("true_lag_ms", [0.0, 7.0, -12.5])
def test_lag_of_gyro_against_arcore_is_recovered(true_lag_ms):
    rng = np.random.default_rng(1)
    # ARCore at 30 Hz: the yaw is the exact integral of the rate (a fine
    # trapezoid sum), so the poses carry no half-frame shift.
    fine = np.arange(0, 20.0, 1e-4)
    rate = _profile(fine)
    yaw_fine = np.concatenate([[0.0], np.cumsum((rate[1:] + rate[:-1]) / 2 * 1e-4)])
    ta = np.arange(0, 20.0, 1 / 30)
    yaw = np.interp(ta, fine, yaw_fine)
    rs = np.array([fr.rot_y(y) @ fr.rot_x(-0.1) for y in yaw])
    ta_ns = (ta * 1e9).astype(np.int64)
    sa_t, sa = arcore_speed(ta_ns, rs)
    # Gyro at 200 Hz on a clock that runs true_lag_ms ahead, with noise.
    tg = np.arange(0, 20.0, 1 / 200)
    sg = np.abs(_profile(tg)) + rng.normal(0, 0.02, tg.size)
    tg_ns = ((tg + true_lag_ms / 1000) * 1e9).astype(np.int64)
    lag, corr, _ = best_lag(sa_t, sa, tg_ns, sg, T4Config())
    assert lag == pytest.approx(true_lag_ms, abs=1.0)
    assert corr > 0.95


def test_the_clock_of_arcore_times_is_named():
    cfg = T4Config()
    boot = [
        capture.ClockSample(boot_ns=10**15, mono_ns=10**12, arcore_ns=10**15 - 10**8)
    ]
    mono = [
        capture.ClockSample(boot_ns=10**15, mono_ns=10**12, arcore_ns=10**12 - 10**8)
    ]
    assert arcore_clock(boot, cfg) == BOOTTIME
    assert arcore_clock(mono, cfg) == MONOTONIC
    assert arcore_clock([capture.ClockSample(boot_ns=1, mono_ns=1)], cfg) is None
