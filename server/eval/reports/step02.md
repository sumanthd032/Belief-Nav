# Step 2 evaluation on simulation

*Simulated results.* All numbers come from the session simulator of D-0045 on the synthetic PJ-block buildings of D-0042 (worst case: LAB 1 to 5 on every floor; mild case: only on floor 5). The Kotlin engine ran unchanged through the replay runner. Raw outputs are under `$BELIEFNAV_DATA/experiments/E-02-0x/`; each has a `run.json` with every config, its hash and the git commit. Regenerate with `uv run python -m beliefnav_eval.step2` (from `server/`).

Integrity terms (docs/09 §3.1): a tick is *committed* when the heaviest hypothesis weighs at least tau and its 95% horizontal error ellipse is under 1.5 m; it is *misleading* when committed and on the wrong floor or more than 2 m off. Rates are per decision tick (2 Hz) over all sessions.

## E-02-01: Calibrating the server's covariance (NEES)

Over 1708 correct fixes in 100 training sessions, the mean NEES of the reported covariance is 10.06 for 4 degrees of freedom: the simulated server under-reports its uncertainty. The fitted inflation is **2.52** (docs/07 §9); after it the mean NEES is 3.99 (consistency interval 3.87 to 4.14). All later runs use this inflation unless marked *uncalibrated*.

## E-02-02: Integrity against availability

**Worst case** (150 test sessions).

| tau | availability | misleading (95% CI) | wrong floor |
|---|---|---|---|
| 0.5 | 93.7% | 3.18% (2.88% to 3.50%) | 3.08% |
| 0.6 | 91.0% | 2.05% (1.82% to 2.32%) | 1.96% |
| 0.7 | 89.3% | 1.56% (1.36% to 1.80%) | 1.47% |
| 0.8 | 86.8% | 1.23% (1.05% to 1.44%) | 1.16% |
| 0.9 | 80.4% | 0.62% (0.50% to 0.77%) | 0.62% |
| 0.95 | 77.4% | 0.42% (0.32% to 0.56%) | 0.42% |
| 0.97 | 75.4% | 0.26% (0.18% to 0.37%) | 0.26% |
| 0.98 | 73.2% | 0.23% (0.16% to 0.33%) | 0.23% |
| 0.99 | 68.5% | 0.11% (0.06% to 0.18%) | 0.11% |
| 0.995 | 63.1% | 0.06% (0.03% to 0.12%) | 0.06% |
| 0.999 | 5.4% | 0.06% (0.03% to 0.12%) | 0.06% |

At tau = 0.97: misleading 0.26% at availability 75.4%. Baselines: *trust the best fix* is misleading on 29.2% of ticks; a *single-hypothesis* tracker (one component) is misleading on 21.39% at availability 89.0%; the *uncalibrated* covariance gives 0.44% at 65.9%.

Time to correct commit (tau 0.97): median 4.7 s (95% CI 3.6 to 4.8); 0 of 150 sessions never commit correctly before they end.

**Mild case** (150 test sessions).

| tau | availability | misleading (95% CI) | wrong floor |
|---|---|---|---|
| 0.5 | 93.7% | 3.15% (2.85% to 3.47%) | 3.05% |
| 0.6 | 91.0% | 2.05% (1.82% to 2.32%) | 1.96% |
| 0.7 | 89.3% | 1.56% (1.36% to 1.80%) | 1.47% |
| 0.8 | 86.8% | 1.23% (1.05% to 1.44%) | 1.16% |
| 0.9 | 80.4% | 0.62% (0.50% to 0.77%) | 0.62% |
| 0.95 | 77.4% | 0.42% (0.32% to 0.56%) | 0.42% |
| 0.97 | 75.4% | 0.26% (0.18% to 0.37%) | 0.26% |
| 0.98 | 73.2% | 0.23% (0.16% to 0.33%) | 0.23% |
| 0.99 | 68.5% | 0.11% (0.06% to 0.18%) | 0.11% |
| 0.995 | 63.1% | 0.06% (0.03% to 0.12%) | 0.06% |
| 0.999 | 5.4% | 0.06% (0.03% to 0.12%) | 0.06% |

At tau = 0.97: misleading 0.26% at availability 75.4%. Baselines: *trust the best fix* is misleading on 29.2% of ticks; a *single-hypothesis* tracker (one component) is misleading on 21.39% at availability 89.0%; the *uncalibrated* covariance gives 0.44% at 65.9%.

Time to correct commit (tau 0.97): median 4.7 s (95% CI 3.6 to 4.8); 0 of 150 sessions never commit correctly before they end.

![Integrity against availability](figures/step02_integrity.png)

## E-02-03: Cue ablations (worst case)

At tau = 0.97, on the same 150 test sessions.

| condition | availability | misleading | wrong floor | median TTC (s) |
|---|---|---|---|---|
| full | 75.4% | 0.26% | 0.26% | 4.7 |
| -text | 75.6% | 0.26% | 0.26% | 4.7 |
| -Wi-Fi | 73.2% | 0.48% | 0.48% | 4.8 |
| -motion | 75.4% | 0.26% | 0.26% | 4.7 |
| -map matching | 75.4% | 0.26% | 0.26% | 4.7 |
| -floor answer | 75.4% | 0.26% | 0.26% | 4.7 |
| -all non-visual | 73.5% | 0.48% | 0.48% | 4.8 |
| -p_D | 77.8% | 0.09% | 0.09% | 4.8 |
| -gravity gate | 76.8% | 0.24% | 0.24% | 4.7 |
| -multi-hypothesis | 89.0% | 21.39% | 21.26% | 1.2 |

## E-02-04: Certifying the commit threshold (Learn-then-Test)

Calibration: 600 fresh sessions per case. Target: misleading-information rate at most 1% with probability at least 0.90 (per-session losses, Hoeffding-Bentkus p-values, fixed-sequence testing from the most conservative tau down). The smallest certified tau is then checked on the test sessions of E-02-02.

| case | certified tau | misleading on fresh sessions | upper 95% bound | availability |
|---|---|---|---|---|
| worst | 0.999 | 0.06% | 0.12% | 5.4% |
| mild | 0.999 | 0.06% | 0.12% | 5.4% |

## E-02-05: Camera prompts, closed loop (worst case)

80 scenarios, each run three times with the same seed: the simulated user follows the engine's information-gain prompts, turns to a random direction from the same action set when prompted, or ignores prompts (passive). The engine commits at the operating tau = 0.97. Run with Wi-Fi evidence off (camera and text only) and on.

| Wi-Fi | condition | median TTC, s (95% CI) | correct commit within 30 s | prompts issued | misleading | availability |
|---|---|---|---|---|---|---|
| Wi-Fi off | IG prompts | 5.4 (4.8 to 5.8) | 97.5% | 3.1 | 0.72% | 72.3% |
| Wi-Fi off | random prompts | 5.4 (4.7 to 7.2) | 98.8% | 3.1 | 0.14% | 73.0% |
| Wi-Fi off | passive | 5.4 (4.8 to 7.2) | 96.2% | 3.2 | 0.33% | 69.1% |
| Wi-Fi on | IG prompts | 5.3 (4.2 to 5.4) | 98.8% | 3.1 | 0.67% | 73.4% |
| Wi-Fi on | random prompts | 5.0 (4.7 to 6.2) | 100.0% | 2.9 | 0.14% | 75.9% |
| Wi-Fi on | passive | 5.4 (4.8 to 7.2) | 97.5% | 3.0 | 0.46% | 71.9% |

![Time to correct commit by prompt policy](figures/step02_prompts.png)

## E-02-06: Robust-prefix availability (worst case)

With prompts off, of 2848 ticks where the belief exists but is not committed, 49.9% carry a usable common prefix (at least 4 m that is right on every live hypothesis), so the user can keep walking while the belief resolves.

*Run time: 250 s on the development laptop.*
