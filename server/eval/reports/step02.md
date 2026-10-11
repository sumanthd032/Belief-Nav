# Step 2 evaluation on simulation

*Simulated results.* All numbers come from the session simulator of D-0045 on the synthetic PJ-block buildings of D-0042 (worst case: LAB 1 to 5 on every floor; mild case: only on floor 5). The Kotlin engine ran unchanged through the replay runner. Raw outputs are under `$BELIEFNAV_DATA/experiments/E-02-0x/`; each has a `run.json` with every config, its hash and the git commit. Regenerate with `uv run python -m beliefnav_eval.step2` (from `server/`).

Integrity terms (docs/09 §3.1): a tick is *committed* when the heaviest hypothesis weighs at least tau and its 95% horizontal error ellipse is under 1.5 m; it is *misleading* when committed and on the wrong floor or more than 2 m off. Rates are per decision tick (2 Hz) over all sessions.

## E-02-01: Calibrating the server's covariance (NEES)

Over 2121 correct fixes in 100 training sessions, the mean NEES of the reported covariance is 10.03 for 4 degrees of freedom: the simulated server under-reports its uncertainty. The fitted inflation is **2.51** (docs/07 §9); after it the mean NEES is 3.99 (consistency interval 3.88 to 4.12). All later runs use this inflation unless marked *uncalibrated*.

## E-02-02: Integrity against availability

**Worst case** (150 test sessions).

| tau | availability | misleading (95% CI) | wrong floor |
|---|---|---|---|
| 0.5 | 92.6% | 2.63% (2.37% to 2.92%) | 2.33% |
| 0.6 | 90.7% | 2.00% (1.77% to 2.25%) | 1.75% |
| 0.7 | 89.6% | 1.53% (1.33% to 1.75%) | 1.30% |
| 0.8 | 86.6% | 1.03% (0.87% to 1.22%) | 0.83% |
| 0.9 | 70.6% | 0.41% (0.32% to 0.54%) | 0.31% |
| 0.95 | 68.1% | 0.22% (0.15% to 0.32%) | 0.15% |
| 0.97 | 66.3% | 0.14% (0.09% to 0.23%) | 0.08% |
| 0.98 | 65.2% | 0.12% (0.08% to 0.20%) | 0.05% |
| 0.99 | 62.7% | 0.05% (0.03% to 0.11%) | 0.01% |
| 0.995 | 59.9% | 0.01% (0.00% to 0.04%) | 0.01% |
| 0.999 | 8.1% | 0.00% (0.00% to 0.03%) | 0.00% |

At tau = 0.97: misleading 0.14% at availability 66.3%. Baselines: *trust the best fix* is misleading on 26.0% of ticks; a *single-hypothesis* tracker (one component) is misleading on 10.97% at availability 83.2%; the *uncalibrated* covariance gives 0.14% at 61.0%.

Time to correct commit (tau 0.97): median 3.0 s (95% CI 3.0 to 3.3); 0 of 150 sessions never commit correctly before they end.

**Mild case** (150 test sessions).

| tau | availability | misleading (95% CI) | wrong floor |
|---|---|---|---|
| 0.5 | 92.6% | 2.64% (2.38% to 2.93%) | 2.33% |
| 0.6 | 90.7% | 2.00% (1.77% to 2.25%) | 1.75% |
| 0.7 | 89.6% | 1.56% (1.36% to 1.78%) | 1.33% |
| 0.8 | 86.5% | 1.07% (0.91% to 1.26%) | 0.86% |
| 0.9 | 70.7% | 0.44% (0.34% to 0.57%) | 0.34% |
| 0.95 | 68.2% | 0.25% (0.18% to 0.35%) | 0.18% |
| 0.97 | 66.4% | 0.14% (0.09% to 0.23%) | 0.08% |
| 0.98 | 65.2% | 0.12% (0.08% to 0.20%) | 0.05% |
| 0.99 | 62.7% | 0.05% (0.03% to 0.11%) | 0.01% |
| 0.995 | 59.7% | 0.01% (0.00% to 0.04%) | 0.01% |
| 0.999 | 8.1% | 0.00% (0.00% to 0.03%) | 0.00% |

At tau = 0.97: misleading 0.14% at availability 66.4%. Baselines: *trust the best fix* is misleading on 26.3% of ticks; a *single-hypothesis* tracker (one component) is misleading on 10.97% at availability 83.2%; the *uncalibrated* covariance gives 0.14% at 61.1%.

Time to correct commit (tau 0.97): median 3.0 s (95% CI 3.0 to 3.3); 0 of 150 sessions never commit correctly before they end.

![Integrity against availability](figures/step02_integrity.png)

## E-02-03: Cue ablations (worst case)

At tau = 0.97, on the same 150 test sessions.

| condition | availability | misleading | wrong floor | median TTC (s) |
|---|---|---|---|---|
| full | 66.3% | 0.14% | 0.08% | 3.0 |
| -text | 66.2% | 0.14% | 0.08% | 3.0 |
| -Wi-Fi | 64.3% | 0.21% | 0.13% | 3.0 |
| -motion | 66.2% | 0.14% | 0.08% | 3.0 |
| -map matching | 66.2% | 0.09% | 0.07% | 3.0 |
| -floor answer | 66.2% | 0.11% | 0.09% | 3.0 |
| -all non-visual | 63.7% | 0.14% | 0.12% | 3.0 |
| -p_D | 66.1% | 0.10% | 0.03% | 3.0 |
| -gravity gate | 66.6% | 0.17% | 0.10% | 3.0 |
| -multi-hypothesis | 83.2% | 10.97% | 9.22% | 1.2 |

## E-02-04: Certifying the commit threshold (Learn-then-Test)

Calibration: 600 fresh sessions per case. Target: misleading-information rate at most 1% with probability at least 0.90 (per-session losses, Hoeffding-Bentkus p-values, fixed-sequence testing from the most conservative tau down). The smallest certified tau is then checked on the test sessions of E-02-02.

| case | certified tau | misleading on fresh sessions | upper 95% bound | availability |
|---|---|---|---|---|
| worst | 0.99 | 0.05% | 0.11% | 62.7% |
| mild | 0.99 | 0.05% | 0.11% | 62.7% |

## E-02-05: Camera prompts, closed loop (worst case)

80 scenarios, each run three times with the same seed: the simulated user follows the engine's information-gain prompts, turns to a random direction from the same action set when prompted, or ignores prompts (passive). The engine commits at the operating tau = 0.97. Run with Wi-Fi evidence off (camera and text only) and on.

| Wi-Fi | condition | median TTC, s (95% CI) | correct commit within 30 s | prompts issued | misleading | availability |
|---|---|---|---|---|---|---|
| Wi-Fi off | IG prompts | 3.6 (3.0 to 4.8) | 100.0% | 5.3 | 0.34% | 67.5% |
| Wi-Fi off | random prompts | 3.6 (3.0 to 5.3) | 100.0% | 6.0 | 0.15% | 67.0% |
| Wi-Fi off | passive | 3.3 (3.0 to 4.8) | 100.0% | 5.1 | 0.17% | 66.7% |
| Wi-Fi on | IG prompts | 3.6 (3.0 to 4.8) | 100.0% | 5.0 | 0.24% | 69.5% |
| Wi-Fi on | random prompts | 3.6 (3.0 to 5.3) | 100.0% | 5.8 | 0.19% | 68.1% |
| Wi-Fi on | passive | 3.0 (3.0 to 4.8) | 100.0% | 4.9 | 0.17% | 68.8% |

![Time to correct commit by prompt policy](figures/step02_prompts.png)

## E-02-06: Robust-prefix availability (worst case)

With prompts off, of 4204 ticks where the belief exists but is not committed, 46.5% carry a usable common prefix (at least 4 m that is right on every live hypothesis), so the user can keep walking while the belief resolves.

## E-02-07: Is the floor posterior calibrated?

The floor posterior is the sum of hypothesis weights per floor. Its top-label reliability (the largest floor probability against whether that floor is the true one) is measured on every tick with a belief in the test sessions of E-02-02. A floor temperature in the form the engine applies (`FusionConfig.floor_temperature`: weights to the power 1/T) is fitted on the calibration sessions of E-02-04 by log loss and checked on the test sessions. The engine keeps T = 1 until field data (S11.4).

| case | test ticks | ECE at T = 1 | fitted T | ECE at fitted T |
|---|---|---|---|---|
| worst | 12975 | 0.020 | 0.89 | 0.018 |
| mild | 12975 | 0.021 | 0.89 | 0.018 |

![Floor posterior reliability](figures/step02_floor_calibration.png)

*Run time: 414 s on the development laptop.*
