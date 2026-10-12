## E-05-03 Vision-language model on the server (P0.3)

vLLM with `--gpu-memory-utilization 0.45`, `--max-model-len 4096`. Need set: 240 training and 240 test needs (seed 2026), the hashing retriever's top 40 places each, prompt templates v1.

| measure | vl-fp8 | vl-awq | text-fp8 |
|---|---|---|---|
| checkpoint | `Qwen/Qwen3-VL-8B-Instruct-FP8` | `cyankiwi/Qwen3-VL-8B-Instruct-AWQ-4bit` | `Qwen/Qwen3-8B-FP8` |
| start-up, s | 36.0 | 78.0 | 76.0 |
| peak GPU memory, MiB | 15661 | 15619 | 14655 |
| completions log-probs | True | True | True |
| door plate read | 'CR 504' | 'CR 504' | n/a |
| P(Yes) matching / other plate | 1.0 / 0.0 | 1.0 / 0.0 | n/a |
| 40 places scored, s (median) | 0.165 | 0.171 | 0.18 |
| need set scored, s | 94.2 | 127.8 | 95.6 |
| test AUROC, raw P(Yes) | 0.966 | 0.957 | 0.963 |
| test AUROC, calibrated | 0.926 | 0.931 | 0.932 |
| test ECE, calibrated | 0.0717 | 0.0744 | 0.0474 |
| empty expansions | 0.0% | 0.0% | 0.0% |

Precision (D-0080): **vl-awq** (AUROC within 0.01; lower GPU memory; FP8 minus 4-bit AUROC +0.009).

D-0016: text model minus VLM AUROC -0.003 (95% interval -0.016 to +0.009, margin 0.03): text model resident: **False**.

