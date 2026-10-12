## E-05-08 Need calibrator before and after D-0092 (server)

All pairs of the test needs (found by meaning and by name). Raw AUROC of the unclipped log-odds: exchangeable 0.9723 (name-found 0.698, 172 pairs); phrasing 0.9665 (name-found 0.865, 118 pairs).

| split | method | AUROC | ECE | ECE 95% interval | Brier | log-loss | name-found AUROC | choices (other, named) |
|---|---|---|---|---|---|---|---|---|
| exchangeable | legacy | 0.9471 | 0.0410 | 0.023 to 0.064 | 0.0750 | 0.2228 | 0.631 | fused, fused |
| exchangeable | new | 0.9720 | 0.0137 | 0.014 to 0.037 | 0.0565 | 0.1747 | 0.698 | fused, pooled |
| phrasing | legacy | 0.9266 | 0.0747 | 0.056 to 0.101 | 0.0954 | 0.2852 | 0.181 | fused, fused |
| phrasing | new | 0.9665 | 0.0582 | 0.041 to 0.082 | 0.0659 | 0.2063 | 0.865 | logodds, pooled |

![Reliability](figures/step05_calib_fix_server.png)

