## E-03-06 Small open models on the laptop CPU

36 test-template needs (every intent), 10 candidates each from the E5 retriever (360 pairs), model `Qwen/Qwen2.5-0.5B-Instruct` in float32 on 4 CPU threads, prompt templates v1. A check of the machinery, not a model choice.

| measure | Qwen2.5-0.5B-Instruct | stub |
|---|---|---|
| AUROC of P(Yes), relevant against not | 0.709 | 0.979 |
| top candidate relevant | 64.0% | 100.0% |

| measure | value |
|---|---|
| recall at 40, E5 small | 83.3% |
| recall at 40, feature hashing | 94.4% |
| expansion, median s | 4.50 |
| scoring, median s per place | 0.411 |
| one need with 40 places, estimated s | 20.9 |
| needs with an empty expansion | 0.0% |

