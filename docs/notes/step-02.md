# Step 2 teaching note: the belief engine in simulation

*For Sumantha, Suchand, Srajan and Vishwas. Read this before a review so any of you can explain how BeliefNav decides which floor you are on, and how we know it works before any scan exists.*

## 1. What Step 2 built, and why it matters
Step 2 built the phone-side brain of BeliefNav and tested it on simulated look-alike floors:
- the **alignment filter** that keeps the map and the AR world lined up;
- the **multi-floor belief** that keeps every plausible floor alive until evidence settles it (contribution C1);
- **camera prompts** chosen by information gain (C2);
- **robust guidance**: the part of the route that is right on every floor (C3);
- **routing**, the **decision layer** and the **guidance states**;
- a **replay runner** that drives the engine from a log, and a **simulator** that writes such logs for a PJ-block-like building.

The engine is plain Kotlin with no Android code, so the exact code that will run on the phone is what we evaluated (D-0023).

## 2. How it works

**The problem.** The ISE floor of the PJ block looks like the floors above and below it. A camera-based server often returns a fix for the *wrong* floor: in our worst-case simulation the top fix is on the wrong floor about a quarter to a third of the time. An app that trusts the best fix shows confident arrows on the wrong floor.

**Hypotheses, not a single answer.** The belief is a small mixture (at most six components). Each component says "the AR world sits *here* in the map" (a 4-DoF alignment: position plus yaw), with an uncertainty and a weight. Each component implies a floor. When a fix arrives, the engine also creates its **floor twins**, the same pose on every other floor, because the fix might itself be a look-alike from another floor.

**How a fix moves the weights.** For each component, every returned fix is classed as:
- *own* (it lands where this component says the camera is): weight times `p_D` times the fix's odds of being correct;
- *alias* (it lands where this component's look-alike floors would put a confuser): weight times the confuser rate;
- *unexplained*: a small factor.

If the component expected to be localized (high `p_D`) but got no own fix, it loses weight. This keeps each fix's influence equal to its real evidence, a factor of about 2 to 60, never millions (D-0049).

**Other evidence.** Room plates read by OCR (strong: "CR 504" is only on floor 5), Wi-Fi fingerprints (floors attenuate signals), stairs and lift events, map matching (a camera inside a wall is unlikely), and the one-tap floor answer after a lift ride. All of it is fused log-linearly with one weight per cue, so a cue can be switched off for ablations.

**Commitment.** The belief commits only when one component weighs at least tau and its 95% error ellipse is under 1.5 m. tau is not guessed: Learn-then-Test picks it so that the rate of misleading guidance stays under 1% with 90% confidence on held-out sessions.

**Prompts.** When the belief is unsure, the engine works out which direction to point the camera so the next high-resolution frame tells the floors apart best (often a room plate), per second of effort. It prompts only when that beats what simply walking on would tell it.

**Robust guidance.** Each hypothesis' route is turned into steps relative to the user ("turn around, walk 14 m"). The longest prefix all hypotheses agree on is given at once; it is right whichever floor is true.

**Key files to open.**
| Topic | File |
|---|---|
| Building lookups | `apps/android/core-map/src/main/kotlin/org/beliefnav/map/BuildingMap.kt` |
| 4-DoF filter | `apps/android/belief/src/main/kotlin/org/beliefnav/belief/Ekf4.kt` |
| Belief | `apps/android/belief/src/main/kotlin/org/beliefnav/belief/BeliefEngine.kt` |
| Routing and prefix | `apps/android/routing/src/main/kotlin/org/beliefnav/routing/` |
| Prompts | `apps/android/active/src/main/kotlin/org/beliefnav/active/ActiveSelector.kt` |
| Decision layer | `apps/android/decision/src/main/kotlin/org/beliefnav/decision/DecisionLayer.kt` |
| Replay runner | `apps/android/replay/src/main/kotlin/org/beliefnav/replay/` |
| Simulator | `server/sim/src/beliefnav_sim/` (`pj_building.py`, `fixes.py`, `session.py`) |
| Evaluation | `server/eval/src/beliefnav_eval/` and the report `server/eval/reports/step02.md` |

## 3. Worked example with real numbers
In 150 simulated walks on the worst-case PJ building (LAB 1 to 5 on every floor), the server's top fix was on the wrong floor or more than 2 m off on **29.2%** of decision ticks. An app that trusts it would mislead users that often. BeliefNav, committing at tau = 0.97, misled on **0.26%** of ticks (95% CI 0.18 to 0.37%) while committed on **75%** of them, and reached a correct commit in a median **4.7 s**. A tracker that keeps one hypothesis misled on 21.4%.

One debugging story worth knowing, because it explains the design: early on, the first server response sometimes held only a fix from the floor above. The belief then had a single component, normalization made it 100% sure, and it committed to the wrong floor in under 2 seconds. Floor twins fixed that. A second bug: comparing Gaussian densities let a precise but unreliable fix (the server rated it 9% likely correct) push the belief from 82% to 2%. Classifying fixes as own, alias or unexplained fixed that (D-0049).

What did **not** work yet: information-gain prompts were no faster than random prompts or no prompts in this simulation, and certifying tau with Learn-then-Test needs more held-out sessions. Both are carried into Step 11 (D-0052). Say this openly in a review; it is how the method is kept honest.

## 4. Likely examiner questions
- **Why not just take the best match from the server?** On look-alike floors it is wrong about a third of the time in our worst case; the belief keeps the alternatives and waits for evidence. Result: 0.26% misleading against 29%.
- **What is a floor twin?** When a fix arrives, the same pose on every other floor is added with a small weight, because the fix itself may be a look-alike from another floor.
- **How can you guarantee "1% wrong"?** The threshold tau is chosen by Learn-then-Test on held-out sessions. In simulation the per-session bound was too conservative to certify tau below 0.999 with 600 sessions; Step 11 uses a tick-level bound with field data.
- **Why prompt the user at all?** A plate like "CR 504" settles the floor in one look. In simulation prompts did not yet beat walking on, because the corridor is full of plates and routine fixes already resolve most cases; Step 11 tests where signs are sparse.
- **Is the phone code the same as what you evaluated?** Yes: the Kotlin engine ran unchanged through the replay runner (D-0023).
- **What if the user takes the lift?** Tracking pauses; afterwards the belief restarts at every lift door, weighted by the measured height change, and the one-tap floor answer adds evidence.

## 5. How to run and demonstrate it
```
cd apps/android && ./gradlew check :replay:installDist      # 370 Kotlin tests, then the runner
cd server && uv run pytest                                   # 411 Python tests
uv run python -m beliefnav_eval.step2                        # all six experiments, about 5 minutes
```
For a review: open `server/eval/reports/step02.md` and the figure `figures/step02_integrity.png`; replay a committed log with `replay --bundle fixtures/buildings/pj_sim_worst --log fixtures/eventlogs/pj_worst_lift.jsonl` and show the `belief` and `decision` lines around the lift ride.

## 6. Words to know
| Word | Meaning |
|---|---|
| Hypothesis / component | One guess of where the AR world sits in the map, with a weight |
| Confuser | A server fix that matched the same spot on another, look-alike floor |
| Floor twin | A copy of a hypothesis on another floor, added because its fix may be a confuser |
| `p_D` | Probability that the server returns the correct fix if this hypothesis is true |
| Misleading-information rate | Share of time the app is committed and wrong (wrong floor or more than 2 m off) |
| Availability | Share of time the app is committed |
| TTC | Time to correct commit |
| Common prefix | The start of the route that is the same under every hypothesis |
| Replay runner | Runs the engine on a recorded or simulated log, exactly as on the phone |

## 7. Update: the real floor layout (D-0061 to D-0063)
After Step 3, the team described the PJ floor: a double loop (three horizontal corridors joined by two vertical ones) that looks the same after a half turn, with floor-specific murals. The simulation was rebuilt to match, and the engine now creates **look-alike twins**: for each fix, the same camera at every view that looks like this one, on other floors and half a turn away on the same floor. The twins come from the map's own view descriptors, so floor twins are just one kind of look-alike. On the new floors, at tau = 0.97, the belief misled on **0.14%** of ticks at **66%** availability, against 26.0% for trusting the best fix and 11.0% for a single-hypothesis tracker; tau = 0.99 is now certified by Learn-then-Test. Prompts still did not beat walking on.


## 8. Update: is the floor probability honest? (E-02-07, D-0074)
The belief says, for example, "floor 5 with probability 0.9". That number is only useful if it is right about 9 times in 10. The audit of Steps 0 to 4 measured this on the 150 test sessions: grouping ticks by the probability the belief gave its top floor and comparing with how often that floor was the true one gives an expected calibration error (ECE) of **0.020**, so the floor probability is honest to about 2 points in simulation. A temperature fitted on the 600 calibration sessions (0.89, a slight sharpening) brings it to 0.018. The phone keeps the temperature at 1 until field data in Step 11 refit it. The same audit fixed two engine edge cases that the simulator never produces: a lift ride without a tracking loss now takes the floors from the start of that ride, and choosing a new destination after arriving starts guidance again.
