import pytest

from beliefnav_eval.gpu_check import GpuCheckConfig, matmul_tflops, windows_free_gb


def test_matmul_tflops_counts_two_n_cubed():
    assert matmul_tflops(1000, 1e-3) == pytest.approx(2.0)


def test_config_expects_blackwell_and_the_wsl_cap():
    cfg = GpuCheckConfig()
    assert cfg.expected_capability == (12, 0)
    assert cfg.wsl_cap_gb == 300.0


def test_windows_free_gb_is_none_outside_wsl(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: None)
    assert windows_free_gb() is None


def test_sim3_residual_is_zero_for_a_similar_copy():
    import numpy as np

    from beliefnav_eval.vision_check import _sim3_residual

    rng = np.random.default_rng(0)
    src = rng.normal(size=(30, 3))
    c, s = np.cos(0.7), np.sin(0.7)
    r = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    dst = 2.5 * src @ r.T + [1.0, -2.0, 0.5]
    assert _sim3_residual(src, dst) < 1e-9
