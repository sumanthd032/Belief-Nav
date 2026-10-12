## E-05-04 Why the fused need calibrator lowers AUROC

Checkpoint `vl-fp8`; 9601 test pairs, 1989 positive.

| score | test AUROC | test ECE |
|---|---|---|
| raw P(Yes), unclipped | 0.9672 |  |
| raw P(Yes), clipped at 1e-6 | 0.9278 | 0.3770 |
| logistic on log-odds, clip 1e-15 | 0.9672 | 0.0602 |
| logistic on log-odds only, clip 1e-6 | 0.9278 | 0.0775 |
| fused calibrator (Step 3 design) | 0.9255 | 0.0755 |
| fused, fitted on the test needs | 0.9286 | 0.0597 |

| group | pairs | positive share | AUROC raw | AUROC fused |
|---|---|---|---|---|
| named | 118 | 0.898 | 0.7917 | 0.1226 |
| by_meaning | 9483 | 0.199 | 0.9277 | 0.9230 |

Pairs with P(Yes) within 0.0001 of 0 or 1: 75.4%; at the log-odds clip: 50.6%.

