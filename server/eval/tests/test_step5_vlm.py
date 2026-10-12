import numpy as np

from beliefnav_eval.step5_vlm import (
    NeedSetConfig,
    Step5VlmConfig,
    bootstrap_lead,
    decide,
    need_set,
)


def rows(sep, k=40, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(k):
        y = rng.random(10) < 0.3
        out.append((np.where(y, sep, 0.0) + rng.random(10), y))
    return out


def res(fp8, awq, text, mem=(14000, 12000)):
    return {
        "vl-fp8": {"auroc_test": fp8[0], "rows": fp8[1], "peak_gpu_mib": mem[0]},
        "vl-awq": {"auroc_test": awq, "peak_gpu_mib": mem[1]},
        "text-fp8": {"rows": text},
    }


def test_need_set_is_fixed():
    a, b = need_set(NeedSetConfig())
    c, d = need_set(NeedSetConfig())
    assert [n.need_id for n in a + b] == [n.need_id for n in c + d]
    assert {n.split for n in a} == {"train"} and {n.split for n in b} == {"test"}


def test_bootstrap_lead_is_zero_for_identical_rows():
    r = rows(0.5)
    lead, lo, hi = bootstrap_lead(r, r, 200, 1)
    assert lead == 0.0 and lo == 0.0 and hi == 0.0


def test_precision_tie_goes_to_lower_memory():
    r = rows(0.5)
    d = decide(res((0.80, r), 0.795, r), Step5VlmConfig(bootstrap=50))
    assert d["vlm_precision"]["chosen"] == "vl-awq"


def test_precision_clear_lead_wins():
    r = rows(0.5)
    d = decide(res((0.85, r), 0.80, r), Step5VlmConfig(bootstrap=50))
    assert d["vlm_precision"]["chosen"] == "vl-fp8"


def test_d0016_flags_a_clearly_better_text_model():
    d = decide(res((0.7, rows(0.2)), 0.7, rows(1.5)), Step5VlmConfig(bootstrap=100))
    assert d["d0016"]["text_model_resident"]
    d = decide(res((0.7, rows(0.5)), 0.7, rows(0.5)), Step5VlmConfig(bootstrap=100))
    assert not d["d0016"]["text_model_resident"]
