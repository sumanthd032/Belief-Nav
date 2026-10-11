# Step 3 evaluation on simulation

*Simulated results.* The need world of D-0053 (the worst-case synthetic PJ building plus objects, opening hours, timetables and hidden outages) and 24000 synthetic needs from 12 intents and named rooms, 8 phrasing templates each, with small surface variation. The model is the deterministic stub of D-0053; the embedder is feature hashing. Real needs come from the formative study (Step 6) and NeedQA (Step 13). Raw outputs are under `$BELIEFNAV_DATA/experiments/E-03-0x/`, each with a `run.json`. Regenerate with `uv run python -m beliefnav_eval.step3` (from `server/`).

Of all needs, 15.0% name a room (lookups outside the conformal layer, D-0054) and 4.0% cannot be satisfied anywhere at their time (outside the coverage statement; the help desk is the right answer).

## E-03-01 Coverage per class (size-minimal sets, lambda = 0)

Mean over 10 random splits per protocol; coverage is the share of satisfiable test needs whose set holds at least one satisfying place, per Mondrian class (the class the classifier assigns). Band: NFR-COV-01, [1 - alpha - 0.02, 1 - alpha + 0.05]. 'In band' counts single splits; 'mean in band' is the criterion of STEPS.md. 'Own threshold' is the share of splits in which the class had enough calibration needs for its own threshold (otherwise the pooled one is used).

| alpha | class | test needs | own threshold | exchangeable coverage | splits in band | mean in band | template-shift coverage | splits in band |
|---|---|---|---|---|---|---|---|---|
| 0.05 | basic | 1464 | 100% | 0.959 (sd 0.007) | 100% | yes | 0.828 (sd 0.173) | 40% |
| 0.05 | academic_admin | 1572 | 100% | 0.957 (sd 0.005) | 100% | yes | 0.932 (sd 0.058) | 60% |
| 0.05 | medical_urgent | 322 | 90% | 0.974 (sd 0.016) | 100% | yes | 0.762 (sd 0.355) | 70% |
| 0.05 | comfort | 1350 | 100% | 0.946 (sd 0.003) | 100% | yes | 0.782 (sd 0.188) | 40% |
| 0.1 | basic | 1464 | 100% | 0.910 (sd 0.008) | 100% | yes | 0.813 (sd 0.182) | 10% |
| 0.1 | academic_admin | 1572 | 100% | 0.914 (sd 0.010) | 100% | yes | 0.897 (sd 0.081) | 30% |
| 0.1 | medical_urgent | 322 | 90% | 0.966 (sd 0.014) | 10% | no | 0.741 (sd 0.349) | 10% |
| 0.1 | comfort | 1350 | 100% | 0.921 (sd 0.011) | 100% | yes | 0.767 (sd 0.193) | 0% |
| 0.2 | basic | 1464 | 100% | 0.814 (sd 0.010) | 100% | yes | 0.721 (sd 0.183) | 30% |
| 0.2 | academic_admin | 1572 | 100% | 0.807 (sd 0.014) | 100% | yes | 0.855 (sd 0.097) | 20% |
| 0.2 | medical_urgent | 322 | 90% | 0.843 (sd 0.059) | 60% | yes | 0.707 (sd 0.358) | 0% |
| 0.2 | comfort | 1350 | 100% | 0.825 (sd 0.012) | 100% | yes | 0.718 (sd 0.225) | 10% |

![Coverage per class](figures/step03_coverage.png)

## E-03-02 Set sizes and clarification

NFR-COV-02 asks for a median set size of at most 3 at alpha 0.1. A set larger than 6 triggers one clarifying question; an empty set sends the person to the help desk.

| protocol | alpha | median size | mean size | clarify rate | empty sets |
|---|---|---|---|---|---|
| exchangeable | 0.05 | 8.4 | 13.65 | 54.4% | 2.7% |
| exchangeable | 0.1 | 3.0 | 5.02 | 24.9% | 7.2% |
| exchangeable | 0.2 | 3.0 | 4.47 | 22.3% | 17.9% |
| template | 0.05 | 4.8 | 7.25 | 34.6% | 15.2% |
| template | 0.1 | 4.4 | 7.02 | 32.3% | 17.5% |
| template | 0.2 | 3.0 | 4.65 | 23.0% | 23.3% |

## E-03-03 Walking at equal coverage

Alpha 0.1, exchangeable protocol, 5 splits. Lambda is chosen on the second calibration split (D-0055). Walking is realised on test needs by replaying the whole loop from the true start: set, clarifying question, DP order, verifier at tau_v 0.5 with the one-tap check, help-desk fallback. Greedy baselines visit the cost-aware set in rule order (nearest, most probable, best probability per metre).

| split | lambda* | coverage (lambda 0 / lambda*) | mean set size | mean walk m | walk saved | greedy walk m (nearest / probability / ratio) | DP vs best greedy |
|---|---|---|---|---|---|---|---|
| 0 | 0.25 | 0.922 / 0.915 | 4.91 / 6.97 | 58.0 / 48.4 | 16.7% | 50.4 / 66.5 / 49.4 | 2.2% |
| 1 | 0.25 | 0.918 / 0.916 | 4.93 / 6.74 | 58.2 / 48.7 | 16.3% | 50.8 / 66.4 / 49.9 | 2.3% |
| 2 | 0.5 | 0.920 / 0.925 | 5.21 / 7.46 | 56.0 / 46.3 | 17.4% | 48.3 / 67.0 / 47.3 | 2.2% |
| 3 | 0.25 | 0.923 / 0.922 | 5.01 / 7.10 | 58.3 / 48.4 | 17.0% | 50.1 / 66.5 / 49.1 | 1.4% |
| 4 | 0.25 | 0.917 / 0.908 | 5.00 / 5.53 | 58.1 / 49.0 | 15.7% | 49.9 / 67.7 / 50.2 | 1.9% |

Walking saved by the cost-aware sets: mean 16.6% (sd 0.6%), better in 5 of 5 splits. DP against the best greedy rule: mean 2.0%.

![Coverage and walking](figures/step03_tradeoff.png)

## E-03-04 Certified loop (Learn-then-Test)

Grid: lambda in [0.0, 0.25, 0.5, 0.75, 1.0], set level in [0.02, 0.05, 0.1, 0.15, 0.2, 0.3], tau_v in [0.3, 0.5, 0.7, 0.85]. alpha_out 0.15, delta 0.1. Settings are ordered by replayed risk on the first calibration split and certified on the second; 'hold' counts certified settings whose bad-outcome rate on fresh test needs is at most alpha_out. The chosen setting is the certified one with the least walking; the last column replaces the verifier by the one-tap confirmation at arrival.

| split | certified | hold on fresh needs | max fresh risk | chosen (lambda, level, tau_v) | fresh risk | walk m | checks per need | risk with confirmation |
|---|---|---|---|---|---|---|---|---|
| exchangeable-0 | 80 of 120 | 80 of 80 | 0.131 | (1.0, 0.15, 0.3) | 0.131 | 48.7 | 0.24 | 0.115 |
| exchangeable-1 | 79 of 120 | 79 of 79 | 0.128 | (0.75, 0.15, 0.3) | 0.128 | 48.2 | 0.21 | 0.110 |
| exchangeable-2 | 98 of 120 | 98 of 98 | 0.144 | (1.0, 0.2, 0.5) | 0.134 | 47.7 | 0.30 | 0.129 |
| template-0 | 75 of 120 | 31 of 75 | 0.204 | (1.0, 0.15, 0.5) | 0.198 | 48.8 | 0.26 | 0.194 |

## E-03-05 Calibration of the need scores

All (need, candidate) pairs of the test split, exchangeable protocol, split 0. `s_tilde` is calibrated against 'a place of the right kind'; `p = s_tilde a_c` against 'satisfies the need at that time' (opening hours, timetables and the hidden outages of the simulated world).

| score | pairs | ECE |
|---|---|---|
| s_tilde vs relevant | 195680 | 0.0209 |
| p vs satisfying now | 195680 | 0.0098 |

![Reliability](figures/step03_reliability.png)

*Run time: 2185 s on the development laptop.*
