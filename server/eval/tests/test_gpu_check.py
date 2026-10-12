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
