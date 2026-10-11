# Step 3 evaluation on simulation

*Simulated results.* The need world of D-0053 (the worst-case synthetic PJ building plus objects, opening hours, timetables and hidden outages) and 24000 synthetic needs from 12 intents and named rooms, 8 phrasing templates each, with small surface variation. The model is the deterministic stub of D-0053; the embedder is feature hashing. Real needs come from the formative study (Step 6) and NeedQA (Step 13). Raw outputs are under `$BELIEFNAV_DATA/experiments/E-03-0x/`, each with a `run.json`. Regenerate with `uv run python -m beliefnav_eval.step3` (from `server/`).

Of all needs, 15.0% name a room (lookups outside the conformal layer, D-0054) and 4.0% cannot be satisfied anywhere at their time (outside the coverage statement; the help desk is the right answer).

## E-03-01 Coverage per class (size-minimal sets, lambda = 0)

Mean over 10 random splits per protocol; coverage is the share of satisfiable test needs whose set holds at least one satisfying place, per Mondrian class (the class the classifier assigns). Band: NFR-COV-01, [1 - alpha - 0.02, 1 - alpha + 0.05]. 'In band' counts single splits; 'mean in band' is the criterion of STEPS.md. 'Own threshold' is the share of splits in which the class had enough calibration needs for its own threshold (otherwise the pooled one is used).

| alpha | class | test needs | own threshold | exchangeable coverage | splits in band | mean in band | template-shift coverage | splits in band |
|---|---|---|---|---|---|---|---|---|
| 0.05 | basic | 1464 | 100% | 0.957 (sd 0.007) | 100% | yes | 0.847 (sd 0.123) | 30% |
| 0.05 | academic_admin | 1572 | 100% | 0.957 (sd 0.005) | 100% | yes | 0.922 (sd 0.066) | 50% |
| 0.05 | medical_urgent | 322 | 90% | 0.974 (sd 0.016) | 100% | yes | 0.862 (sd 0.253) | 80% |
| 0.05 | comfort | 1350 | 100% | 0.964 (sd 0.003) | 100% | yes | 0.765 (sd 0.217) | 40% |
| 0.1 | basic | 1464 | 100% | 0.910 (sd 0.008) | 100% | yes | 0.829 (sd 0.130) | 10% |
| 0.1 | academic_admin | 1572 | 100% | 0.914 (sd 0.010) | 100% | yes | 0.890 (sd 0.088) | 20% |
| 0.1 | medical_urgent | 322 | 90% | 0.966 (sd 0.014) | 10% | no | 0.852 (sd 0.256) | 10% |
| 0.1 | comfort | 1350 | 100% | 0.921 (sd 0.011) | 100% | yes | 0.751 (sd 0.220) | 0% |
| 0.2 | basic | 1464 | 100% | 0.811 (sd 0.011) | 100% | yes | 0.742 (sd 0.127) | 30% |
| 0.2 | academic_admin | 1572 | 100% | 0.810 (sd 0.012) | 100% | yes | 0.842 (sd 0.097) | 40% |
| 0.2 | medical_urgent | 322 | 90% | 0.843 (sd 0.059) | 60% | yes | 0.820 (sd 0.274) | 10% |
| 0.2 | comfort | 1350 | 100% | 0.822 (sd 0.010) | 100% | yes | 0.700 (sd 0.243) | 10% |

![Coverage per class](figures/step03_coverage.png)

## E-03-02 Set sizes and clarification

NFR-COV-02 asks for a median set size of at most 3 at alpha 0.1. A set larger than 6 triggers one clarifying question; an empty set sends the person to the help desk.

| protocol | alpha | median size | mean size | clarify rate | empty sets |
|---|---|---|---|---|---|
| exchangeable | 0.05 | 6.0 | 8.47 | 41.9% | 2.9% |
| exchangeable | 0.1 | 3.0 | 5.01 | 24.8% | 7.1% |
| exchangeable | 0.2 | 3.0 | 4.48 | 22.3% | 17.9% |
| template | 0.05 | 3.8 | 5.70 | 29.7% | 14.9% |
| template | 0.1 | 3.6 | 5.48 | 28.0% | 17.0% |
| template | 0.2 | 2.9 | 4.39 | 22.1% | 22.9% |

## E-03-03 Walking at equal coverage

Alpha 0.1, exchangeable protocol, 5 splits. Lambda is chosen on the second calibration split (D-0055). Walking is realised on test needs by replaying the whole loop from the true start: set, clarifying question, DP order, verifier at tau_v 0.5 with the one-tap check, help-desk fallback. Greedy baselines visit the cost-aware set in rule order (nearest, most probable, best probability per metre).

| split | lambda* | coverage (lambda 0 / lambda*) | mean set size | mean walk m | walk saved | greedy walk m (nearest / probability / ratio) | DP vs best greedy |
|---|---|---|---|---|---|---|---|
| 0 | 0.5 | 0.922 / 0.915 | 4.89 / 5.99 | 42.3 / 36.4 | 14.1% | 38.1 / 47.9 / 37.5 | 3.0% |
| 1 | 0.25 | 0.918 / 0.908 | 4.91 / 5.75 | 42.3 / 36.5 | 13.6% | 37.5 / 48.1 / 37.4 | 2.4% |
| 2 | 0.5 | 0.921 / 0.922 | 5.21 / 6.29 | 42.0 / 36.3 | 13.4% | 38.0 / 47.8 / 37.3 | 2.6% |
| 3 | 0.25 | 0.921 / 0.920 | 4.97 / 5.99 | 42.0 / 37.0 | 11.8% | 38.2 / 49.2 / 38.0 | 2.6% |
| 4 | 0.25 | 0.917 / 0.908 | 5.00 / 5.52 | 42.2 / 36.5 | 13.6% | 37.1 / 48.7 / 37.5 | 1.8% |

Walking saved by the cost-aware sets: mean 13.3% (sd 0.8%), better in 5 of 5 splits. DP against the best greedy rule: mean 2.5%.

![Coverage and walking](figures/step03_tradeoff.png)

## E-03-04 Certified loop (Learn-then-Test)

Grid: lambda in [0.0, 0.25, 0.5, 0.75, 1.0], set level in [0.02, 0.05, 0.1, 0.15, 0.2, 0.3], tau_v in [0.3, 0.5, 0.7, 0.85]. alpha_out 0.15, delta 0.1. Settings are ordered by replayed risk on the first calibration split and certified on the second; 'hold' counts certified settings whose bad-outcome rate on fresh test needs is at most alpha_out. The chosen setting is the certified one with the least walking; the last column replaces the verifier by the one-tap confirmation at arrival.

| split | certified | hold on fresh needs | max fresh risk | chosen (lambda, level, tau_v) | fresh risk | walk m | checks per need | risk with confirmation |
|---|---|---|---|---|---|---|---|---|
| exchangeable-0 | 75 of 120 | 75 of 75 | 0.138 | (1.0, 0.15, 0.7) | 0.135 | 38.8 | 0.49 | 0.134 |
| exchangeable-1 | 60 of 120 | 60 of 60 | 0.130 | (0.75, 0.1, 0.5) | 0.114 | 38.7 | 0.29 | 0.110 |
| exchangeable-2 | 78 of 120 | 78 of 78 | 0.145 | (0.75, 0.15, 0.3) | 0.145 | 37.6 | 0.22 | 0.124 |
| template-0 | 58 of 120 | 16 of 58 | 0.194 | (0.75, 0.1, 0.3) | 0.189 | 38.4 | 0.20 | 0.167 |

## E-03-05 Calibration of the need scores

All (need, candidate) pairs of the test split, exchangeable protocol, split 0. `s_tilde` is calibrated against 'a place of the right kind'; `p = s_tilde a_c` against 'satisfies the need at that time' (opening hours, timetables and the hidden outages of the simulated world).

| score | pairs | ECE |
|---|---|---|
| s_tilde vs relevant | 195680 | 0.0268 |
| p vs satisfying now | 195680 | 0.0131 |

![Reliability](figures/step03_reliability.png)

*Run time: 2341 s on the development laptop.*
