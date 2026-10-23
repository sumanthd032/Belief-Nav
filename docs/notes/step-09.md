# Step 9 teaching note: the localization service and its evaluation

For the four of us, to read before a review or the viva. Decisions are cited as D-NNNN (`DECISIONS.md`); the step report is D-0157, the experiments are E-09-01 to E-09-06 (`EXPERIMENTS.md`).

## 1. What Step 9 built, and why it matters

The phone knows how it moved (ARCore) but not where it is in the building. Step 9 built the server half that answers "where is this photo?": `POST /v1/localize` takes one camera frame and its gravity direction, and returns up to five possible poses in the map, each with a covariance and a probability `p_correct` that it is right.

Two things make this BeliefNav and not a plain localizer:

- the answer keeps a hypothesis on every floor that looks plausible, so a look-alike corridor on another floor is not silently dropped;
- `p_correct` and the covariance are calibrated: a fix with `p_correct` 0.9 is right about 90% of the time, so the phone's belief can weigh it honestly.

We also built the tools to prove it: a ground truth for held-out walks, a one-command harness (recall, wrong floor, latency), a model benchmark and the calibrator fit.

## 2. How it works

**In words.** A request goes through eight stages.

1. A global descriptor of the photo (MegaLoc) is compared with every keyframe of the map; the 30 most similar are kept.
2. They are grouped by floor and place. We keep the best 4 places, and always the best place of every floor that appears, so the other floor stays alive.
3. Local features (ALIKED) of the photo are matched with LightGlue to the best 2 keyframes of each place, all 8 pairs in one GPU call.
4. Matches to keyframe points that have a 3D position give 2D-3D pairs; PnP with RANSAC finds the camera pose.
5. A pose whose "up" disagrees with the phone's gravity by more than 4 degrees is dropped.
6. The covariance comes from how well the pose fits its inliers, multiplied by a fitted factor (239).
7. Six numbers describe how trustworthy the pose is (inliers, inlier ratio, retrieval similarity, the margin to the best other floor, reprojection error, gravity error); a logistic calibrator turns them into `p_correct`.
8. Near-duplicate poses are merged and the best five returned.

Urgent requests (COLD, ACTIVE) go first. If the phone sends a newer routine query before the old one started, the old one gets HTTP 410 ("replaced"), so the phone stops waiting for it.

Calibrators belong to a reconstruction, so they live per map version in `$BELIEFNAV_DATA/localization/<map_version>/calibrators`. Map Studio copies them to the new version when it publishes (the keyframes stay the same). A version without them is refused with HTTP 503 and `/healthz` says DEGRADED, because an uncalibrated probability would break rule 6.

**Ground truth.** We need to know where each held-out photo really was. Reconstructing the held-out walk together with the map drifted about 1 m away from the map itself, so instead each held-out frame is registered on the map at full resolution. That kept 887 of 1,962 frames, with an error of about 2.4 cm and 0.15 degrees (checked against ARCore's relative motion).

**Files to open.**

| What | File |
|---|---|
| The endpoint, queue, unloading, health | `server/api/src/beliefnav_api/localize/routes.py`, `service.py` |
| One request, calibrators | `server/api/src/beliefnav_api/localize/pipeline.py` |
| Clusters, covariance, merge | `server/api/src/beliefnav_api/localize/geometry.py` |
| GPU models and batched matching | `server/api/src/beliefnav_api/localize/models.py` |
| Dense fallback (off) | `server/api/src/beliefnav_api/localize/fallback.py` |
| Ground truth, harness, calibration, benchmark | `server/eval/src/beliefnav_eval/ground_truth.py`, `localize_eval.py`, `localize_calib.py`, `model_bench.py` |
| Thresholds | `LocalizationConfig` in `server/beliefnav_core/src/beliefnav_core/config/components.py` |
| Rule 6 test | `server/eval/tests/test_p_correct_calibration.py` |

## 3. Worked example with real numbers

**Time.** One request at close (E-09-06): retrieval 12 ms, matching 81 ms, PnP 13 ms; p50 108 ms, p95 153 ms, against a budget of 150 ms at p50.

**From `p_correct` to evidence.** A right answer typically has `p_correct` 0.98. The phone does not use 0.98 directly; it compares it with how often fixes were right in the calibrator's training data (`docs/07 §3.3`). That base rate is 863 correct of 1,157 candidates, 0.746 (D-0156). The odds are

`o = (0.98 / 0.02) x (0.254 / 0.746) = 49 x 0.340 = 16.7`

so this fix makes its pose about 17 times more likely than before. With the old placeholder prior of 0.5 the same fix counted as 49 times, about three times too strong.

**Calibration check.** On walk S2, which the calibrator did not see, the probabilities are grouped into 10 bins of about 74 fixes. Before the fix (L2 penalty 1e-4) the top bins predicted 0.95 to 1.00 against 0.80 to 0.93 observed. With the penalty of 0.02 the same walk gives, for example, 0.972 predicted against 0.905 observed and 0.821 against 0.797; every bin lies inside its Wilson interval, and the cross-validated ECE is 0.025 (D-0154).

## 4. Likely examiner questions

- *Why keep the best cluster of every floor?* Because aliasing between floors is our core problem: if retrieval puts the wrong floor first, the right floor must still be in the answer for the belief to recover.
- *How good is your ground truth?* 2.4 cm and 0.15 degrees, measured against ARCore's relative motion between neighbouring frames, about 10 times smaller than the 0.25 m threshold we report.
- *Why not SuperPoint or SALAD?* We measured them: MegaLoc recall@1 92.3% against SALAD 83.8% and BoQ 87.7% on our floor; ALIKED 51.2% against SuperPoint 32.6% within 1 m on equally built maps (D-0147).
- *Why is the dense fallback off?* It rescued only 2 of 15 extra answers within 3 m and added about 2 s. Our failures are wrong retrieval and no overlap, not low texture (E-09-04).
- *What does NEES 4 mean?* For a 4-DoF error that really follows the stated covariance, the normalised squared error averages 4. Ours averages 4.00 on held-out fixes after inflation, but the median is 0.17: the errors are heavy-tailed, so the belief must never treat one fix as decisive.
- *Is the calibration trustworthy with two walks?* Partly. We choose the penalty on the same two folds we score, so the numbers are slightly optimistic; the third walk in Step 10 is the clean test (D-0158).
- *What happens if a map is republished?* Studio copies the calibrators; a new reconstruction is refused until it is refitted, and the old version is unloaded from GPU memory.

## 5. How to run it and demonstrate it

On the server, from `server/`:

```
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_eval.localize_eval \
  --map ~/bn-data/maps/bmsce_pj/bmsce_pj_v3-ccfe7001 --gt ~/bn-data/experiments/s9_gt_ref \
  --out ~/bn-data/experiments/demo --variants default
```

It takes about 15 s and writes `report.md` (recall, wrong floor, latency, floor height). Then:

- `tools/server-health.sh` shows the `localization` line (version, calibrator, factor);
- `curl --cacert ~/.config/beliefnav/tls/server.crt https://127.0.0.1:8443/healthz` shows the same as JSON;
- `uv run pytest eval/tests/test_p_correct_calibration.py -v` shows the calibration tests.

## 6. Words to know

- **Retrieval:** finding the most similar keyframes by one descriptor per image.
- **PnP:** finding a camera pose from 2D points in the photo and their 3D positions.
- **RANSAC:** trying many small random subsets of matches and keeping the pose most matches agree with.
- **Covariance inflation:** multiplying the stated uncertainty so that it matches the errors we actually see.
- **ECE:** expected calibration error, the average gap between predicted probability and observed frequency.
- **Wilson interval:** a confidence interval for a proportion that stays sensible near 0 and 1.
- **NEES:** normalised estimation error squared; 4 on average for a correct 4-DoF covariance.
- **Base rate:** the share of correct fixes in the calibrator's training data, 0.746 here.
- **HTTP 410:** "gone"; here, the request was replaced by a newer one of the same phone.
