# Step 1 teaching note: the shared foundations

*For Sumantha, Suchand, Srajan and Vishwas. Read this before a review so any of you can explain what the foundations are and why they come first.*

## 1. What Step 1 built, and why it matters
Step 1 built the pieces that every later part of BeliefNav stands on, in both languages the project uses: Kotlin (phone) and Python (server, simulation, evaluation).
- **Frame math**: how to convert between the map, the AR world and the two camera conventions.
- **Clock conversion**: how to put sensor times and camera times on one clock.
- **Configuration**: one object per component that holds every threshold, with a fingerprint (hash).
- **Data contracts**: the exact shape of every message between phone and server, every map file and every log line.
- **Calibration toolkit**: the statistics that turn raw scores into honest probabilities and certify thresholds.
- **A synthetic building** with two look-alike floors, so Steps 2 and 3 can test the algorithms before any scan exists.

The most expensive bugs in an AR navigation system are silent ones: a sign flip in a transform, a pose paired with the wrong image, a phone and a server that disagree on a field name, a "90% confident" that is really 60%. Step 1 makes each of these fail loudly in a test.

## 2. How it works

**One answer, checked in two languages.** Frame math exists twice by necessity (the phone runs Kotlin, the server runs Python). Python writes **golden fixtures**: 237 input and output cases in `fixtures/frames/`. Some answers are written down by hand (for example, a quarter turn about the vertical axis), the rest come from random inputs. Kotlin must reproduce every one to 1e-9. If someone changes the math in one language only, a test fails.

**Frames in one sentence each.** The map frame M and ARCore's world frame A both have +y up, so they differ only by a turn about the vertical (yaw) and a shift: four numbers, `(tx, ty, tz, yaw)`. ARCore's camera looks down its minus z axis; OpenCV's looks down plus z; the flip `F = diag(1, -1, -1)` converts between them. One relocalization fix gives `T_{M<-A} = T_{M<-C_cv} F T_{A<-C_gl}^-1`. A correct fix keeps "up" pointing up, so its **tilt** is near zero; a wrong match usually tilts, and the 4 degree gate rejects it.

**Clocks.** Android sensors stamp events with a clock that keeps counting while the phone sleeps; ARCore uses one that stops. The app logs pairs of both clocks every minute. `ClockMap` uses those pairs to convert any sensor time to ARCore time, following slow drift, and refuses to convert times that fall in a gap where the phone slept.

**Configs and their fingerprint.** Every threshold lives in a config object (`BeliefConfig`, `RoutingConfig`, and so on), with units in the field names (`gravity_gate_deg`, `prefix_min_length_m`). Each config has a SHA-256 hash computed from a canonical text form that Python and Kotlin produce byte for byte. Every experiment records the configs and hashes, so a number in the paper can always be traced to the exact settings.

**Contracts.** Pydantic models in Python define every message (localize, need, verify), every map file and every event in a session log. They are exported as JSON Schemas to `schemas/`. Python writes example payloads; Kotlin must read each one and write it back unchanged. That is how the phone and server are kept in agreement.

**Calibration.** A calibrator maps a raw score to a probability that matches reality (when it says 0.8, the event happens 80% of the time). ECE measures the gap. The conformal quantile and Learn-then-Test turn held-out data into guarantees, for example "the wrong-floor commit rate is at most 1%, with 90% confidence".

**Key files to open.**
| Topic | Python | Kotlin |
|---|---|---|
| Frames | `server/beliefnav_core/src/beliefnav_core/frames/__init__.py` | `apps/android/core-frames/src/main/kotlin/org/beliefnav/frames/Frames.kt` |
| Golden fixtures | `server/beliefnav_core/src/beliefnav_core/frames/golden.py` | `.../core-frames/src/test/.../GoldenFramesTest.kt` |
| Clocks | (Kotlin only) | `.../frames/clock/ClockMap.kt` |
| Configs | `server/beliefnav_core/src/beliefnav_core/config/components.py` | `apps/android/core-contracts/src/main/kotlin/org/beliefnav/contracts/config/PhoneConfigs.kt` |
| Contracts | `server/beliefnav_core/src/beliefnav_core/schemas/` | `apps/android/core-contracts/src/main/kotlin/org/beliefnav/contracts/` |
| Calibration | `server/beliefnav_core/src/beliefnav_core/calibration/` | (Step 2 adds applying calibrators) |
| Building | `server/sim/src/beliefnav_sim/mini_building.py` | `.../core-contracts/src/test/.../MiniBuildingTest.kt` |

## 3. Worked examples with real numbers
**A fix, checked.** Take a true alignment `T_{M<-A}` of (2.0, 0.0, -3.0 m, yaw 0.5 rad) and an ARCore camera pose 1.4 m above the floor, turned 0.52 rad and pitched slightly down. Build the PnP result the server would return, then run `alignment_from_fix`: it gives back (2.0, 0.0, -3.0, 0.5) exactly, with a tilt of 1.5e-17 rad (zero up to rounding). Add a 5 degree pitch error to the fix and the tilt reads 5.0 degrees, above the 4 degree gate: the fix is rejected before it can mislead the belief.

**A guarantee, checked.** Calibrate a conformal threshold on 300 examples for 90% coverage. The textbook rule picks the 271st smallest score. Over 4,000 different calibration draws, its true coverage fell below 90% in 47.6% of draws: right on average, wrong for almost half of the deployments. The PAC rule picks the 278th score instead and fell short in 6.4% of draws, under the 10% it promises. This is why BeliefNav uses the PAC version (`docs/07 §5.3`).

**A calibrator, checked.** A simulated model that is three times too confident has ECE 0.157 on held-out data. Isotonic calibration fitted on a separate split brings it to 0.013.

## 4. Likely examiner questions
- **Why implement frame math twice? Isn't that risky?** It is the riskiest code, which is why both versions must pass the same 237 golden cases, some with hand-derived answers. Every other phone algorithm exists only once, in Kotlin (D-0023).
- **Why only 4 degrees of freedom?** The map and ARCore both know where "up" is from gravity, so only yaw and position are unknown. Estimating pitch and roll from noisy fixes would tilt the whole AR world; the tilt then becomes a free outlier test.
- **What goes wrong if timestamps are mixed?** The image would be paired with a pose from a different moment, so a correct fix would look wrong. Sensor events would be offset by however long the phone ever slept, which breaks stair and lift detection.
- **How do you know the phone and server agree on the data format?** Python writes example payloads from its models; Kotlin reads and rewrites each one, and the trees must be equal. We broke one Kotlin field name on purpose and the test failed.
- **What does "calibrated" mean, and how is it measured?** Predicted probabilities match observed frequencies. Measured with ECE and reliability diagrams on held-out data; every probability in BeliefNav gets a calibrator (`docs/07 §9`).
- **What is Learn-then-Test?** A way to choose a threshold (for example the commit threshold) so that a risk (wrong-floor commits) stays below a target with a stated confidence, using held-out data and multiple-testing control.

## 5. How to run and demonstrate it
```
cd server && uv run pytest                  # 349 Python tests
cd apps/android && ./gradlew check          # 292 Kotlin tests plus ktlint
python3 tools/check_text.py --all           # writing style
```
For a review: open `fixtures/frames/alignment_from_fix.json`, show one case, then run both test suites to show the same file passing in two languages. Show `fixtures/buildings/mini_v0/text_anchors.json`: the room plates differ only in the floor digit, which is the confusion BeliefNav is built to handle. Show the green CI run on GitHub.

## 6. Words to know
| Word | Meaning |
|---|---|
| Frame | A coordinate system; `T_{X<-Y}` moves points from frame Y into frame X |
| 4-DoF | Four degrees of freedom: x, y, z and yaw |
| Tilt | How far a measured transform tips "up" away from vertical |
| Golden fixture | A stored input and correct output that every implementation must reproduce |
| Contract | The exact agreed shape of a message or file |
| JSON Schema | A machine-checkable description of a JSON document |
| Calibration | Making predicted probabilities match real frequencies |
| ECE | Expected calibration error: the average gap between confidence and accuracy |
| Conformal quantile | A threshold from held-out scores that guarantees coverage |
| PAC | "Probably approximately correct": the guarantee holds for this calibration set with probability at least 1 - delta |
| Learn-then-Test | Choosing parameters with a certified bound on a risk |
| NEES | A check that an estimator's stated uncertainty matches its real errors |
