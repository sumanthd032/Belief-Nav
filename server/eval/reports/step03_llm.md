## E-03-06 Small open models on the laptop CPU

36 test-template needs (every intent), 10 candidates each from the E5 retriever (360 pairs), model `Qwen/Qwen2.5-0.5B-Instruct` in float32 on 4 CPU threads, prompt templates v1. A check of the machinery, not a model choice.

| measure | Qwen2.5-0.5B-Instruct | stub |
|---|---|---|
| AUROC of P(Yes), relevant against not | 0.746 | 0.979 |
| top candidate relevant | 72.0% | 96.0% |

| measure | value |
|---|---|
| recall at 40, E5 small | 83.3% |
| recall at 40, feature hashing | 91.7% |
| expansion, median s | 4.53 |
| scoring, median s per place | 0.390 |
| one need with 40 places, estimated s | 20.1 |
| needs with an empty expansion | 0.0% |

