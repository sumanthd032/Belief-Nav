# Step 6 teaching note: the first scans and the wrong-floor experiment

*For Sumantha, Suchand, Srajan and Vishwas. Read this before a review so any of you can explain how we scanned the PJ block, what the G2 number means, and why it changed the wording of our first claim.*

## 1. What Step 6 built, and why it matters
Step 6 is where BeliefNav first met the real building:
- **the scans**: on 2026-10-15 we walked floors 5 and 6 of the PJ block with the A56 in capture mode: one long mapping walk (S1) per floor, five stair walks between them, and two shorter held-out walks (S2) on floor 5;
- **the session check** (S7.0's validator) on every scan, with an HTML report per session;
- **floor maps** of 5 and 6, built on the server from the scans;
- **the decisive experiment (G2)**: how often a standard localizer puts a floor 5 photo on floor 6, or in the wrong place on floor 5;
- **three cross-checks**: our localization stack on the public 7-Scenes dataset, our belief engine replayed on the same photos, and a published look-alike detector (Doppelgangers);
- **the formative study kit**: survey, observation sheet, interview guide, signage audit and the analysis script. The study itself runs later (D-0110).

Why it matters: our first contribution (C1) says that a navigation app should know when it might be on the wrong floor or at a look-alike spot. That claim needs a measured problem. Step 6 measured it.

## 2. How it works

**Scanning.** The phone records a 1080p video with ARCore's pose (where the phone is, from its own tracking) stored beside every frame, plus IMU, Wi-Fi scans and our taps (Stairs start, Lift door, Set floor). S1 walks every corridor both ways; S2 is a separate walk used only as test queries, never for building the map.

**Building a floor map.** We pick sharp keyframes from the video, find local features (ALIKED) and match them (LightGlue), and triangulate 3D points. The plain way, where the map solver works out every camera position from images alone, failed: the floor folded onto itself, because corridors look the same in both directions and the floor is nearly symmetric under a half turn (E-06-03). So we triangulate the points from ARCore's own camera positions, which are accurate over short distances, and let a bundle adjustment fine-tune them (D-0107). The result holds the floor together within 18 cm of ARCore.

**The G2 experiment.** Each S2 photo (one per 2 m walked) goes through a plain localizer: find the 30 most similar map images over *both* floors (MegaLoc), match features, solve the camera pose (PnP), accept if at least 15 matches agree. We then ask: did it pick the right floor, and is it within 2 m of the true place? Truth comes from ARCore's track of the S2 walk.

**The belief replay.** The same fixes are fed, with their timing, into our Kotlin belief engine through the replay runner. The engine keeps several hypotheses (floor 5 here, floor 6 there), weighs each fix by a calibrated `p_correct` (from the match count and the gravity error), and only commits to a position when it is at least 97% sure.

**Key files to open.**
| Topic | File |
|---|---|
| Scan protocol | `docs/specs/08-*.md` §2 |
| Video keyframes from scans | `server/mapping/src/beliefnav_map/keyframes.py` |
| Floor maps from ARCore poses | `server/mapping/src/beliefnav_map/reconstruct.py`, `server/mapping/configs/floor_map.json` |
| The G2 experiment | `server/mapping/src/beliefnav_map/aliasing.py` |
| Belief replay | `server/eval/src/beliefnav_eval/belief_replay.py` |
| 7-Scenes check | `server/eval/src/beliefnav_eval/sevenscenes.py` |
| Doppelgangers check | `server/eval/src/beliefnav_eval/doppelganger.py` |
| Formative study | `study/formative/`, `server/eval/src/beliefnav_eval/formative.py` |
| Results | `EXPERIMENTS.md` E-06-01 to E-06-07; the decision D-0109 |

## 3. Worked example with real numbers
280 floor 5 test photos went to the plain localizer. It returned a position for 270 (96.4%).
- 25 of the 270 were on floor 6: **9.3% wrong floor** (95% interval 4.7 to 15.1%).
- 87 were on floor 5 but more than 2 m off, median 20 m: **32.2% wrong place**.
- So 41.5% of the answers would have misled a user.
- When floor 6's image was the single best retrieval match, the localizer chose floor 6 35.1% of the time.

The same fixes through the belief engine, over 1,508 ticks of walking: committed 72.0% of the time, **misleading 4.1%, wrong floor 0%**. The other 28% of the time the app would say "not sure" instead of guessing.

Why the engine does so well: right fixes have a median of 562 matching points, wrong ones only 66 to 116. The calibrated `p_correct` learns that, and a low-confidence fix cannot pull the belief to floor 6 alone.

The gate rule (`docs/16 §5`): at least 10% means C1 as planned; 3 to 10% means broaden C1; below 3% means find more look-alikes. 9.3% falls in the middle band, so C1 now covers integrity in general: wrong floors and wrong places (D-0109).

## 4. Likely examiner questions
- **Is 9.3% a big number?** One answer in eleven puts you on the wrong floor, with no warning. And the wrong-place rate on the right floor is three times higher. Both are reported.
- **Why only floor 5 queries?** Floor 6 was locked before its test walk could be done (D-0102). The rate is measured one way; we say so wherever we report it.
- **Why not use plain hloc for the maps?** We tried. It folded the floor (E-06-03). That is itself evidence for C1: look-alikes break mapping, not only localization.
- **Is your localization stack any good, or are the errors yours?** On 7-Scenes it matches hloc's published median errors within about half a centimetre on six of seven scenes (E-06-05). The seventh, Stairs, has repeated steps and twice the published error: the same look-alike effect at a small scale.
- **Why not use a learned look-alike detector?** We tested Doppelgangers (ICCV 2023). It separated right from wrong fixes worse than the plain match count (AUROC 0.88 against 0.92), probably because it was trained on outdoor landmarks (E-06-07).
- **How much does ARCore drift?** About 3 m over 100 m walked against our map fixes, and roughly 1 m in height over 15 to 25 minutes. The belief engine corrects it with each fix.
- **Is the 4.1% interval reliable?** Ticks are correlated, so a plain interval is too narrow. Read it as two real wrong stretches in 14 minutes of walking.

## 5. How to run and demonstrate it
On the server (data in `~/bn-data`):
```
cd ~/beliefnav/server
uv run beliefnav-map validate ~/bn-data/sessions/session_20261015T065300Z
uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_eval.belief_replay --out /tmp/replay_demo
```
For a review, open a validator HTML report from `~/bn-data/experiments/s6_1_validation_server/`, then the E-06-03 plots (the folded floor) next to the E-06-04 floor map, then the G2 table in `EXPERIMENTS.md`.

## 6. Words to know
- **S1, S2**: the mapping walk of a floor, and a separate walk used only as test queries.
- **Look-alike (aliasing)**: two places that look the same to the camera, on one floor or across floors.
- **Wrong floor / wrong place**: a returned position on the other floor, or on the right floor but more than 2 m off.
- **Misleading**: a position given to the user that is wrong in either way.
- **Gate G2**: the decision rule that set how strongly the paper leads with wrong floors.
- **Triangulate from ARCore poses**: build the 3D map points using the phone's own tracked camera positions instead of solving them from images.
- **`p_correct`**: the calibrated chance that one localizer fix is right.
- **Commit**: the belief engine is sure enough (97%) to show a position.
- **AUROC**: how well a score separates right from wrong cases; 1 is perfect, 0.5 is guessing.
