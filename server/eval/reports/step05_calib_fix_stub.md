## E-05-07 Need calibrator before and after D-0092 (stub)

E-03-05 protocol (training templates 0 to 2, test part of templates 3 to 7, needs of the four need classes): the legacy method must reproduce E-03-05's ECE of 0.0209.

| method | pairs | ECE | AUROC | choices (other, named) |
|---|---|---|---|---|
| legacy | 195680 | 0.0209 | 0.9898 | fused, fused |
| new | 195680 | 0.0209 | 0.9898 | fused, fused |

All pairs of the test needs (found by meaning and by name). Raw AUROC of the unclipped log-odds: exchangeable 0.9683 (name-found 0.379, 3771 pairs); phrasing 0.9829 (name-found 0.177, 3160 pairs).

| split | method | AUROC | ECE | ECE 95% interval | Brier | log-loss | name-found AUROC | choices (other, named) |
|---|---|---|---|---|---|---|---|---|
| exchangeable | legacy | 0.9871 | 0.0266 | 0.025 to 0.029 | 0.0156 | 0.0854 | 0.935 | fused, fused |
| exchangeable | new | 0.9871 | 0.0266 | 0.025 to 0.029 | 0.0156 | 0.0854 | 0.935 | fused, fused |
| phrasing | legacy | 0.9998 | 0.0137 | 0.013 to 0.015 | 0.0025 | 0.0175 | 0.966 | fused, fused |
| phrasing | new | 0.9998 | 0.0137 | 0.013 to 0.015 | 0.0025 | 0.0175 | 0.966 | fused, fused |

![Reliability](figures/step05_calib_fix_stub.png)

