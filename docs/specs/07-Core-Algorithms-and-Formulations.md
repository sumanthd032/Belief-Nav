# 07: Core Algorithms and Formal Formulations

This document defines the technical core of **BeliefNav**. Each algorithm is specified precisely enough to implement and test. Notation is consistent across sections; module names refer to `docs/05` (HLD) and `docs/06` (LLD).

**Contents**
1. Frames, poses and conventions
2. Gravity-aware 4-DoF map↔AR alignment filter (single hypothesis)
3. Aliasing-aware multi-hypothesis localization belief (Gaussian-mixture filter with multi-cue evidence)
4. Active human-in-the-loop disambiguation (information-gain camera-pointing prompts)
5. Conformal need grounding (calibrated candidate sets with coverage guarantee)
6. Expected-cost sequential search routing, with closed-loop verification
7. Hypothesis-robust guidance (common-prefix instructions) and reliability-aware routing
8. The dual-belief decision layer (guide / disambiguate / verify / ask)
9. Calibration of every probability in the system

---

## 1. Frames, poses and conventions

| Symbol | Frame | Convention |
|---|---|---|
| **M** | Map frame of a building | metres, right-handed, **+y up** (gravity = −y), origin at the main-entrance node. Same "up" convention as ARCore. |
| **A** | ARCore world frame of the current app session | +y up, gravity-aligned, origin and yaw arbitrary per session |
| **C_gl** | ARCore/OpenGL camera | x right, y up, z backward (−z is the viewing direction) |
| **C_cv** | OpenCV camera (PnP, SfM) | x right, y down, z forward |

- `T_{X←Y}` ∈ SE(3) maps points expressed in Y into X: `p_X = T_{X←Y} p_Y`.
- ARCore `Camera.getPose()` at frame time t gives `T_{A←C_gl}(t)`. Use `getPose()`, **not** `getDisplayOrientedPose()`, for anything that is paired with the CPU image and its intrinsics.
- PnP (OpenCV/PoseLib) gives `T_{C_cv←M}`.
- Axis flip: `F = diag(1, −1, −1)`, so `p_{C_gl} = F p_{C_cv}`. In homogeneous form `F₄ = diag(1,−1,−1,1)`, and `F₄ = F₄⁻¹`.
- `R_y(ψ)` is the rotation by yaw ψ about +y.

**Single-fix alignment measurement.** For a query frame with ARCore timestamp t:

```
T_{M←A} = T_{M←C_cv} · F₄ · T_{A←C_gl}(t)⁻¹ ,     with T_{M←C_cv} = (T_{C_cv←M})⁻¹
```

`T_{A←C_gl}(t)` must be the ARCore pose **of the frame that was sent**. Read it from a ring buffer indexed by `Frame.getTimestamp()`, never as "the current pose".

All of this frame math lives in **one** module per language (`core-frames` on the phone, `beliefnav_core.frames` on the server), and both pass the same golden fixtures with synthetic poses: round trips, the axis flip, gravity preservation.

---

## 2. Gravity-aware 4-DoF map↔AR alignment filter

### 2.1 Why 4 DoF
Both M and A are gravity-aligned, so the true `T_{M←A}` is a rotation about the vertical axis plus a translation: state **x = (t_x, t_y, t_z, ψ)**. Estimating a full 6-DoF transform from noisy fixes would let pitch and roll errors tilt the whole AR world. The 4-DoF model removes that failure mode and halves the unknowns.

### 2.2 Measurement model
Each accepted localization fix k gives the camera position `p^M_k` and yaw `ψ^M_k` in M. ARCore gives the same camera's position `p^A_k` and yaw `ψ^A_k` in A at the same timestamp. The model is

```
h(x) = [ R_y(ψ) p^A_k + t ;  wrap(ψ + ψ^A_k) ]        z_k = [ p^M_k ; ψ^M_k ]
```

The measurement covariance `R_k` comes from the PnP covariance: the inverse Gauss-Newton Hessian of the inlier reprojection errors, propagated to position and yaw, then inflated by a calibrated factor (§9).

**Linearization.** h is linear in t and nonlinear in ψ:
`∂h_p/∂ψ = R_y'(ψ) p^A_k`, where `R_y'` is the derivative of the yaw rotation. The lever arm `p^A_k` can be tens of metres, so yaw error turns into translation error. The EKF handles this correctly. Re-anchoring the state whenever `‖p^A‖ > 50 m` (re-expressing A relative to a recent ARCore anchor) keeps the linearization well conditioned.

### 2.3 Process model
VIO drift grows with distance walked, so `x_k = x_{k−1} + w_k` with `w_k ~ N(0, Q(d_k))`:

```
Q(d) = diag(σ_h² d, σ_v² d, σ_h² d, σ_ψ² d)       d = path length walked since last update (m)
```

Initial values: σ_h = 0.05 m/√m, σ_v = 0.02 m/√m on flat floors (inflated during stair episodes), σ_ψ = 0.4°/√m. These are tuned on recorded sessions in Phase P3. The evidence base is in `research-papers/02/FINDINGS.md` §2: ARCore drifts from ≈ 0.1 m per 100 m on loops up to 14.4 cm/m in the worst case, and by metres on stairs.

If ARCore reports a tracking-state change (`PAUSED → TRACKING`), Q is inflated by about ×100 plus 10° in yaw. ARCore may have reset or re-anchored its frame: it "occasionally updates its internal coordinate system", and phones lost tracking in 80-85% of walk-away scenes in one study. `TrackingFailureReason` values are logged as free labels for the localizability map.

### 2.4 Gating (the cheap, powerful part)
A fix is rejected before the update if **either** test fails:
1. **Gravity-consistency gate.** Let `R_meas` be the rotation of the measured `T_{M←A}` (§1). Its tilt `δ = arccos(e_yᵀ R_meas e_y)` must be < δ_max = 4°. A correct fix in two gravity-aligned frames has near-zero tilt. A wrong match, or PnP on aliased geometry with a different orientation, usually does not. It costs nothing, and it is a strong outlier test that is easy to leave out by mistake.
2. **Mahalanobis gate.** The innovation `ν = z − h(x)` must satisfy `νᵀ S⁻¹ ν < χ²₄(0.999)`, with `S = H P Hᵀ + R`. The exception is the first fix after initialization or after a hypothesis spawn (§3).

### 2.5 Rendering-side smoothing
AR content is rendered with `T̃_{M←A}`, a *rate-limited* copy of the filter mean. Each frame moves at most 0.25 m/s in translation and 8°/s in yaw toward the mean. A correction above 1.5 m or 20° is shown as an explicit "re-aligning" transition, never a silent jump. Screen-space filtering of projected positions is deliberately avoided: it makes world-locked content lag behind camera motion. ARCore's own camera pose is smooth, so only the map correction needs smoothing.

---

## 3. Aliasing-aware multi-hypothesis localization belief

### 3.1 Belief representation
The belief over where the AR session sits in the building is a Gaussian mixture of 4-DoF alignment hypotheses:

```
b(x) = Σ_j w_j · N(x; μ_j, P_j)        j = 1..J (J ≤ 6), Σ w_j = 1
```

Every hypothesis also carries a discrete **floor** `f_j` and a **place id** `ρ_j` (the nav-graph node nearest the camera). In a building with similar floors, the typical ambiguous belief has two or three components that differ mainly in `f_j`, and sometimes in which of two identical corridor wings the user is in.

### 3.2 Server fix → candidate measurements
A relocalization request returns up to K = 5 hypotheses from *different places or floors* (docs/06 §3.2). Each hypothesis i has a measurement `z_i`, covariance `R_i`, and a feature vector `φ_i` = (PnP inliers, inlier ratio, retrieval similarity, retrieval margin to the best other-floor candidate, mean reprojection error, fraction of inliers on well-observed 3D points).

A calibrated classifier (§9) turns `φ_i` into `π_i = P(fix i is correct | φ_i)`.

### 3.3 Update (association, spawn, re-weight)
For each server response:
1. **Associate.** For every component j and measurement i that pass both gates against j, compute the measurement likelihood `ℓ_{ij} = N(ν_{ij}; 0, S_{ij})`. Associate each measurement to at most one component (greedy by likelihood). An associated pair gets a standard EKF update of `(μ_j, P_j)`.
2. **Weights (gated association, aliasing-aware).** Under component j, each returned fix i that passed the gravity gate is classified by gating with the soft covariance `S_ij + Σ_alias` (component and measurement uncertainty plus the confuser spread `Σ_alias`, about 1 m horizontally, 0.3 m vertically, 5°):
   - **own** if it lies at j's predicted camera pose: likelihood `p_D(j) · o_i`, with `o_i = [π_i / (1 − π_i)] · [(1 − π₀) / π₀]` the fix's calibrated odds of being correct relative to the base rate π₀ of the calibrator's training data (`MixtureConfig.fix_prior_correct`, written as `prior_correct` in `p_correct.json`, D-0156). If several fixes are own, the one with the highest odds is j's own fix and the others count as confusers;
   - **alias** if it lies at one of j's **look-alike twins** (below), or at j's state moved by whole storeys onto another floor (a **stacked look-alike**: the same stairwell or corridor directly above or below, D-0178): likelihood `c_a = a / K_j`, the rate of confusers per twin (`a` the share of wrong fixes that are look-alike confusers, `K_j` the number of twins of j's view);
   - **unexplained** otherwise: a small likelihood `c_u`.
   If no fix is j's own, the factor `(1 − p_D(j))` applies. Then `w_j ← w_j · Π_i L_ij^β_visual`.
   - `p_D(j)` is the probability that the true place would have been returned if component j is correct, read from the localizability map at j's camera place and heading (§4.2): a component predicted to be in a well-localizable view that receives *no* supporting fix loses weight. Without the localizability map it is a constant.
   - The strict Mahalanobis gate (§2.4) still decides which fix updates j's state (EKF update with the best own fix).
   - *Why this form.* Comparing Gaussian densities across components lets volume effects decide floors: a precise own match has a density hundreds of times higher than a broad confuser density, so even a fix the server rates 9% likely to be correct would move the floor belief by a factor of hundreds, and a correct fix just outside the gate would count as uniform clutter. Gating into own, alias and unexplained keeps each fix's influence equal to the evidence it carries (its `p_correct` and `p_D`), typically a factor of 2 to 60 per response.
3. **Spawn, with look-alike twins.** Any measurement with `π_i ≥ π_spawn` (0.5) that is associated to no component spawns a new component with weight `w = π_i · w_new` (w_new = 0.2 before normalization); with an empty belief, every fix with `π_i ≥ 0.05` spawns with weight `π_i`. Each spawned component comes with its **look-alike twins**, with weight `w · (1 − π_i) · a / (K π_i)` times the alias score of the view. A fix may itself be a confuser, so without twins a lone confuser would create a one-component belief that is certain by normalization alone. This is how the alternative hypotheses enter the belief and stay alive until evidence removes them.
   - *Look-alike views* are found from the bundle's view signatures (§4.2): the views whose descriptors have cosine similarity at least 0.85 with the camera's view (place and heading bin), on another floor or more than 10 m away on the same floor, at most K = 5, most similar first. On look-alike floors the same place on every other floor is a look-alike; on a floor with half-turn symmetry, as in the PJ block, so is the view half a turn about the floor centre. A floor-specific mural in view removes look-alikes.
   - *The twin of a state* puts the camera at the look-alike view: with n and n' the two view nodes and d the turn between their heading bins, the camera position p maps to `R_y(d)(p − n) + n'` and the yaw to `yaw + d`, so the state's translation maps to `R_y(d)(t − n) + n'`. For another floor (d = 0) this is the floor shift.
   - **Floor history** (D-0178). While ARCore tracks without a break, the alignment `T_{M←A}` cannot jump by a storey, so every answer of the tracking stretch constrains which floor each component's alignment puts the camera on. The belief keeps, for the current stretch (at most `floor_history_s`, 300 s), each answer's ARCore camera height and the floor and `π` of each of its hypotheses. For an alignment with vertical offset `t_y` it scores the history: per answer, the camera stood on the floor `F(y_A + t_y)` (the floor within one storey below that height; none outside the mapped floors); the best hypothesis on that floor counts as own (`p_D · o`), every other as a confuser (`a`), and no hypothesis on that floor as a missed detection (`1 − p_D`). A component spawned from a fix, and each of its twins, starts with its spawn weight times `exp(β_visual (H(new) − H(best)))`, the history ratio against the most likely component, so a hypothesis that moves the floor pays for every past answer that put the camera on the other floor. A tracking break (lift, pocket) clears the history.
4. **Normalize, prune, merge.** Normalize weights. Prune components with w < 0.01. Merge two components with the same floor whose means are within 1 m / 5° (moment-matched merge). The best component of each floor is never pruned and keeps at least `floor_alternative_min_weight` (0.001) times `min(1, exp(β_visual (H(j) − H(best))))`, its floor history against the most likely component, so keeping a floor alive never erases the evidence against it.

### 3.4 Non-visual evidence (no barometer required)
Each cue multiplies component weights by a likelihood ratio. All are optional and degrade gracefully when absent.

**(a) Scene-text evidence.** On-device OCR (ML Kit) returns strings `s` with box size, confidence and bearing.
- For component j, the **predicted visible text set** `V_j` is the set of map text anchors inside the camera frustum at component j's camera pose. An anchor counts as visible if its range is under its legibility distance (estimated from box height at mapping time) and its facing normal is within 70° of the view direction.
- Match `s` to anchors by normalized Levenshtein similarity ≥ 0.8 after normalization: uppercase, collapse O/0 and I/1 confusions, strip punctuation.
  - If `s` matches an anchor in `V_j`: `L_j = 1 − ε_ocr`.
  - If `s` matches an anchor that exists in the map but **not** in `V_j`: `L_j = ε_mis`, with ε_mis ≪ 1 because the string is unlikely to be read there.
  - If `s` matches no anchor anywhere: `L_j = 1` (uninformative; posters change).
- Duplicate strings (exit signs, "FIRE EXTINGUISHER") have many anchors across floors and so carry little information automatically. This addresses the duplicate-sign failure reported by TWC-SLAM (IROS 2025).
- **Floor-digit confusion.** On look-alike floors, room numbers differ mainly by the floor digit ("ISE-204" vs. "ISE-304"), which is exactly where OCR confuses characters. The OCR likelihood must use the **measured** confusion rate, never an optimistic one. In `feasibility-lab/`, assuming ε = 0.02 when the true rate was 0.05 let single misreads commit to the wrong floor 4.7% of the time.
- **Two consistent reads (D-0191).** A read whose matched anchors do not cover every floor (a floor-deciding plate) counts only when `confirm_reads` (2) reads of the same anchor set arrive within `confirm_window_s` (10 s), and then counts once; further reads of that plate inside the window are skipped, since one plate seen in consecutive frames is the same evidence. A single floor-digit misread therefore never moves the floor. Strings found on every floor count at once, as above.
- **Room numbers** are usually unique per floor, which makes them the strongest floor cue. The map, not a hard-coded rule, decides which strings are informative.
- **Legibility is physics-limited.** ML Kit needs characters ≥ 16 px, so `D_max ≈ f_px · h_char / 16`. With a VGA frame (f ≈ 500 px), a 25 mm plaque letter reads only within ≈ 0.8 m; with a 1080p stream (f ≈ 1,500 px), within ≈ 2.3 m. The map stores the measured character height per anchor. The predicted visible set `V_j` uses this range. Active prompts (§4) capture a **high-resolution frame** and lead the user within range.
- *Optional:* **directional signs** ("Rooms 301-320 →", SignLoc 2025) add a likelihood term. It tests whether the arrow points along the nav-graph route to the named place under component j.

**(b) Wi-Fi evidence (opportunistic).** Android throttles foreground Wi-Fi scans to 4 per 2 minutes, so this cue is sparse.
- When a scan arrives, compute its similarity to the mapping fingerprints near each component's place.
- Use a Gaussian kernel on RSSI over the union of BSSIDs, with missing APs set to −100 dBm. Normalize by the number of common APs.
- `L_j = exp(−d²_j / 2τ²)`, with τ calibrated on held-out scans. Access-point sets usually differ strongly between floors, which makes this a cheap floor cue.

**(c) Motion/transition evidence.**
- **Stairs.** The phone detects floor-change episodes from the tracked ARCore height alone (`MotionDetector`, S11.3): an episode starts when the height changes faster than 0.15 m/s over one second, stays open across a level pause of up to 8 s while still short of a storey (the landing between two flights), and ends after 2 s level; it counts when `|Δy|` reached 2.2 m within 60 s. A peak vertical speed of 0.7 m/s or more makes it a lift ride (lifts reach 1.2 m/s, stairs 0.25 to 0.35), otherwise stairs. Tracking breaks under 3 s (a featureless landing) are skipped; longer ones abandon the episode. On the campus sessions it found 9 of 10 floor changes with no false episode (E-11-01). The camera's own motion carries each component across floors; components with no staircase near them after a stairs episode are down-weighted.
- **Elevators.** A lift ride ARCore tracks through is detected as above, by its vertical speed. A ride with a long tracking loss gives no motion event: without a barometer it cannot be told from a pocketed phone, so the server's answers and the one-tap floor question carry it. On exit, the belief re-initializes with one component per landing of that elevator, taken from the nav graph: the shaft is the lift door nearest the camera before the ride under the most likely component (within `lift_door_radius_m`, 10 m), its landings are its doors on the floors its lift edges reach, one per floor, facing out. Only lift edges in the map join floors: the phone infers no shaft from doors stacked above each other and no landing on a floor without a door (D-0199), since lifts in one lobby can serve different floors (the PJ block's odd and even lifts, D-0101). With no door near, the landings of every lift door (D-0076). The floor question offers the floors of these landings, or, with the ridden lift unknown, every floor some lift joins to another; it is not asked when fewer than two mapped floors are possible.
  - The UI asks a one-tap question ("Which floor did you get off at?", one button per floor the lift reaches, and "Not sure"). The decision layer opens it after a lift episode, or when tracking returns after a loss of at least 8 s with the likeliest camera near a lift door in the 20 s before (`DecisionConfig.floor_question_*`); it closes on an answer, on "Not sure", after 30 s, or, once it has shown for `floor_question_min_s` (10 s), when a fix since it opened leaves the belief committed, and no camera prompt is issued while it is open. The decision event carries the floors offered (`floor_question`). The answer is treated as evidence with a calibrated reliability (`floor_answer_reliability`), not as ground truth. Every stairs or lift episode also asks for a `COLD` query (docs/06 §6.2).
- **Continuity.** Between fixes, components propagate with ARCore odometry (§2.3). Any component whose propagated position leaves walkable space by more than 1.5 m is down-weighted by a map-matching term. This is a cheap occupancy check against the floor's walkable mask.

**(d) Fusion and calibration of the fused posterior** (fixes the conditional-independence assumption). The cues are correlated: a room plate and the visual fix often come from the same image. A naive product of likelihood ratios is therefore over-confident. We use a **log-linear fusion** instead:
```
log w_j ∝ log w_j^prior + Σ_k β_k · log L_j^(k)
```
with weights β_k ∈ [0, 1] per cue (visual, text, Wi-Fi, motion, map-matching) fitted on held-out sessions. A **temperature/isotonic recalibration** of the resulting floor posterior follows. Calibration of the *fused* floor posterior (ECE, reliability diagram) is a reported result (docs/09 §3.3).

### 3.5 Commitment and integrity
- The belief is **committed** when `max_j w_j ≥ τ_commit` and the committed component's 95% horizontal error ellipse is under 1.5 m.
- **τ_commit is certified, not guessed.** It is the smallest threshold whose upper confidence bound on the wrong-commit rate meets the integrity target (e.g., ≤ 1%), certified by Learn-then-Test on held-out sessions. *Prototype result:* calibrated likelihoods + certified τ = 0.97 gave 0.29% wrong commits at 98.7% availability with camera prompts (78.5% availability without prompts), vs. a 50% wrong-floor rate for "trust the best fix".
- Only a committed belief drives precise, world-locked AR arrows (§7.3).
- The system logs **integrity events**: being committed while actually wrong (wrong floor, or error > 2 m against ground truth). The evaluation reports the integrity-risk rate next to availability (docs/09). This vocabulary follows the integrity literature for visual navigation (Zhu, Meurer & Günther, NAVIGATION 2022).

---

## 4. Active human-in-the-loop disambiguation

### 4.1 Idea
A robot can choose where to look to localize itself; this is active localization (e.g., Hanlon et al., ICRA 2024). A human user cannot be steered like a robot, but can be **asked** to point the phone in a specific direction or take a few steps.
- When the belief is ambiguous, the system computes which request is expected to remove the most uncertainty per second of user effort.
- It then shows that request as an AR/haptic prompt, e.g., "Point the camera at the sign above the door on your left."

### 4.2 Precomputed view signatures (offline, docs/08 §8)
For each nav-graph place node n (sampled roughly every 2 m) and each of B = 8 heading bins b, the map stores a signature `σ(n,b)`:
- `g(n,b)`: global descriptor (MegaLoc) of the nearest mapping keyframe in pose space;
- `T(n,b)`: IDs of text anchors legible from (n,b);
- `L(n,b)`: **localizability**, the empirical probability that a relocalization query from (n,b) returns a correct fix. It is estimated by relocalizing held-out frames of a second mapping session; a model-based fallback uses the count of well-triangulated 3D points in view.

### 4.3 Observation model
Actions are relative-yaw bins `a ∈ {0, ±45°, ±90°, ±135°, 180°}` (turn the phone) plus optional short walks to an adjacent node. Under component j, action a points the camera at heading bin `b_j(a)`, determined by component j's yaw. The possible outcomes are "fix supports component k" (k = 1..J) or "no fix":

```
P(o = k | j, a) = L(n_j, b_j(a)) · κ_{jk}(a)
P(o = ∅ | j, a) = 1 − L(n_j, b_j(a))
κ_{jk}(a) = softmax_k( −β · d(σ(n_j,b_j(a)), σ(n_k,b_k(a))) )
```

Here `d` combines descriptor distance with text-set disagreement:
`d = ‖g_j − g_k‖² + γ · |T_j △ T_k|`, where △ is symmetric difference, so different legible text strongly separates hypotheses. β and γ are fitted on held-out sessions (§9).

### 4.4 Action selection
Expected information gain, with H the Shannon entropy over component weights:

```
IG(a) = H(w) − Σ_o P(o | a) · H(w | o, a),     P(o | a) = Σ_j w_j P(o | j, a)
```

The system picks `a* = argmax_a IG(a) / (c(a) + c₀)`, where `c(a)` is the expected effort in seconds (rotation angle / 60°·s⁻¹, plus walking distance / 1.0 m·s⁻¹) and c₀ = 1 s.
- If `IG(a*) < 0.1` bit, it falls back to "keep walking along the common prefix" (§7.1).
- Compute: J ≤ 6 and |A| ≤ 12, so the cost is negligible on the phone.

### 4.5 Execution
1. Render an off-screen indicator (an arrow at the screen edge, inside a ring that fills as the camera turns) plus a haptic tick when the camera heading is within ±15° of the target. The target heading is fixed in ARCore's world from the pose the prompt was chosen on, and alignment ends only past 20°, so jitter at the edge does not tick twice (`PromptTracker`, module `decision`). When the bin contains a known text anchor, show a short label ("the sign above the door").
2. Once aligned and stable for 300 ms on tracked frames, the phone logs `PROMPT_ALIGNED`, sends an `ACTIVE` relocalization request and reads text on the next free frame at **full resolution** (the 1920×1080 CPU image, docs/06 §6.2). The query image stays at the routine size, because the `p_correct` calibrators are fitted on routine queries (D-0192). The screen says "Hold still" until both frames are taken (at most `capture_max_s`, 2 s), then "Thanks".
3. Then update the belief (§3).

One prompt is open at a time: the next waits until the last was carried out, skipped (`PROMPT_DISMISSED`) or timed out (`prompt_timeout_s`, 10 s), and then `prompt_cooldown_s` (4 s); commitment closes an open prompt. The phone records each prompt's latency, from the camera frame the decision was made on to the prompt on screen (`prompt_latency_ms` in the guidance summary; docs/10 P6.2 asks for under 100 ms).

This is evaluated against passive behaviour, random prompts, LangLoc-style verbal/tap questions (the human as a *sensor*), one-tap floor confirmation and generic "look around" coaching (docs/09 §3.4-3.5). We also report prompt compliance and latency, a fitted effort model `c(a)`, and IG calibration (predicted vs. realized entropy drop).

---

## 5. Conformal need grounding

### 5.1 Problem
- **Input:** a need utterance `q` (e.g., "I need to print my assignment"), the context `κ` (time, day, user constraints such as step-free access, current belief), and the building's functional scene graph `G` (docs/08 §6).
- **Output:** a **set** of candidate places/objects `C(q) ⊆ V(G)` that, with probability ≥ 1 − α, contains **at least one** place that satisfies the need, plus a satisfaction probability `p_c` for each member.

### 5.2 Scoring pipeline
1. **Expansion.** An LLM rewrites q into needed affordances/attributes (e.g., `{printer, print shop, xerox counter, library with printing}`). This adds recall for indirect needs.
2. **Recall stage.** Dense retrieval of the top-N nodes (N = 40) from G, using text embeddings of each node's name, aliases, caption, affordances and text anchors (multilingual embedding model), unioned over the expanded affordances.
3. **Precision stage.** For each candidate c, a local instruction-tuned LLM gets the need and a structured description of c (type, floor, name, aliases, affordances, services). It is asked "Could this place satisfy the need when it is open and working? Answer Yes or No." The score is `s(q,c) = P(Yes)`, read from token log-probabilities. Opening hours, timetables and outages are not in the prompt: they enter through the availability term `a_c(κ)` of §5.4, which is exact for hours and timetables and does not rely on the model reading a clock.
   - Open-weight models running locally expose log-probs, which makes this exact and cheap: 40 short prompts with a shared prefix take about one to two seconds on the server GPU (measured in P0.3).
4. **Fusion and calibration.** A logistic calibrator produces the final `s̃(q,c)` from the LLM log-odds, the retrieval similarity, the affordance overlap and the name share (`1/k` when the need names c and k-1 other places with the same name). The log-odds are `log P(Yes) − log P(No)` taken straight from the log-probs, never clipped: a confident model puts many pairs beyond any probability clip, which would tie them (D-0092). Pairs found by name and pairs found by meaning are fitted separately, and each group keeps the fused model only where it beats a log-odds-only model on held-out training needs (grouped by need); name-found pairs below a minimum count share a log-odds model pooled over all pairs. It is fitted on the training split only, disjoint from the conformal calibration splits.

### 5.3 Split-conformal calibration (set-valued truth)
- **Calibration data.** `D_cal = {(q_m, κ_m, Y_m)}`, m = 1..n, where `Y_m ⊆ V(G)` is the set of all places that satisfy need m in context κ_m. Annotation protocol in docs/09 §5.
- **Nonconformity score.** Per calibration example, the score of its *best* satisfying candidate, using the satisfaction probability `p(q,κ,c) = s̃(q,c) · a_c(κ)` of §5.4 so that the set targets places that satisfy the need *now*:

```
r_m = 1 − max_{c ∈ Y_m} p(q_m, κ_m, c)          (r_m = ∞ when no member of Y_m was retrieved)
q̂  = the ⌈(n+1)(1−α)⌉-th smallest of {r_1, …, r_n}
C(q) = { c : 1 − p(q, κ, c) ≤ q̂ }
```

Needs that nothing in the building can satisfy at that time (`Y_m = ∅`) are outside the coverage statement; for them the correct behaviour is the help-desk fallback, which the outcome risk of §6.4 checks.

- **Guarantee.** By standard split-conformal arguments, if calibration and test needs are exchangeable, `P( C(q) ∩ Y(q) ≠ ∅ ) ≥ 1 − α`. This is the property that matters for a need: one satisfying place is enough.
- **Attribution.** This "at least one acceptable option" construction is **standard**: KnowNo, CoRL 2023, Appendix A3; Conformal Language Modeling, ICLR 2024. We use it and cite it; it is not claimed as new.
- **Per-deployment guarantee (PAC / training-conditional).** The marginal quantile guarantees coverage only *on average over calibration draws*; in `feasibility-lab/`, about 50% of single draws fell slightly below 1 − α. Use the PAC quantile `k = Binom⁻¹(1 − δ; n, 1 − α) + 1`, so that coverage ≥ 1 − α holds with probability ≥ 1 − δ for *this* calibration set (prototype: 5-10% of draws below target at δ = 0.1). Use ≥ 300 calibration needs per Mondrian class.
- **Conditional coverage (Mondrian variant).** Calibrate separately per need *class*: basic needs, academic/admin, medical/urgent, and "comfort" needs such as quiet, seating or charging. No class can then be systematically under-covered. A class with fewer than the minimum number of calibration needs uses the pooled threshold.
- **Named places.** A need that names a room ("take me to CR 504", "Dr. Rao's cabin") is a lookup, not a conformal set: the candidates are the rooms with that name (k of them, each the intended one with probability `1/k`), visited in the exact order of §6.2 with mutually exclusive outcomes.

### 5.3b Search-cost-aware conformal sets (the novel part of the need side)
Standard conformal procedures minimize *set size*. For navigation, the quantity that matters is the **expected walking cost to satisfaction** of the sequential search the set induces (§6). We use a score family that trades semantic score against travel cost from the user's (uncertain) position:

```
s_λ(q, c) = s̃(q, c) − λ · d̄(start, c) / d_ref          λ ∈ Λ (small grid, e.g. 0 … 1)
```

1. Split the calibration data into `D_cal1` and `D_cal2`.
2. For each λ, compute the any-of conformal threshold `t̂_λ` on `D_cal1` (§5.3). The coverage guarantee holds for each fixed λ.
3. Choose `λ*` by minimizing the **mean DP expected walking cost** (§6.2) of the induced sets on `D_cal2`, adding the effort of one clarifying question (`clarify_cost_m`, in metres of walking) for sets larger than `K_max`. Selecting on a disjoint split keeps validity. Alternatively, run Learn-then-Test over (λ, t) with family-wise error control.
4. Report, at equal coverage, the walking cost and set size against size-minimal conformal sets.

**Nearest prior work (cite):** Compact Conformal Subgraphs (2026) makes sets compact in graph structure. Conformal decision theory (ICRA 2024) and decision-theoretic conformal prediction (2025) make sets decision-optimal. Pandora's Regret (2026) scores predictions by the cost of sequential search. **None uses the expected sequential walking cost from an uncertain start as the efficiency criterion of an any-of set.** Safe claim: "conformal *search* sets whose efficiency is the expected walking cost to satisfaction".

**Expected effect size (be honest).** On synthetic data the walking saving at equal coverage was modest: −3.6% ± 4.0% (sd over 10 splits; better in 70-80% of splits). The real effect must be measured on NeedQA in the BMSCE building. If it is small, report the coverage-walking trade-off curve rather than claiming a large saving.
- **Clarification.** If `|C(q)| > K_max` (6), the system asks one clarifying question (KnowNo-style "ask for help"). Candidate questions split the set by floor or by kind of place (classroom, lab, cabin, or the object's name); answers beyond four are merged into "somewhere else". The question asked minimizes the expected post-answer set size, with each answer weighted by its share of the members' satisfaction probabilities. If `C(q) = ∅`, it routes to the help desk node.

### 5.4 From set to satisfaction probabilities
- For routing, each member gets `p_c = P(satisfies | q, κ) = s̃(q,c) · a_c(κ)`.
- `a_c(κ)` is the **availability** prior: deterministic for opening hours and timetabled room occupancy; learned or default for "working printer", "water available", and similar.
- Members are treated as conditionally independent. Correlated failures (e.g., the whole block's power is out) are a stated limitation.

---

## 6. Expected-cost sequential search with closed-loop verification

### 6.1 Formulation
Given candidates `c_1..c_n ∈ C(q)` with probabilities `p_i`, a start distribution (the pose belief), and walking costs `d(·,·)` along the nav graph (turn-aware, accessibility-constrained, §7.2), choose an **order** π that minimizes the expected walking cost until the need is satisfied:

```
E[cost(π)] = Σ_{k=1}^{n} ( Π_{m<k} (1 − p_{π_m}) ) · d(π_{k−1}, π_k)  +  ( Π_{m≤n} (1 − p_{π_m}) ) · C_fail
```

`π_0` is the start and `C_fail(l)` is the cost of the fallback from the last place l: walking to the help desk plus a penalty. The searcher may give up before the set is exhausted, so an order can be a subset of the set. The first leg uses the belief-averaged cost `d̄(start, c) = Σ_j w_j d(ρ_j, c)`. When the phone does not know where it is yet (an empty belief), `d̄(start, c)` is the mean of `d(v, c)` over the nav nodes v that reach c, so the cost-aware set score keeps its usual scale; the plan is solved again from the live belief once guidance commits a position (D-0204). The need service computes `d` as shortest paths on the nav graph with the router's edge and floor-change weights but without turn costs; turn-aware routing stays on the phone.

### 6.2 Exact dynamic program
The probability of reaching a state depends only on the *set* already visited, not its order, so the following DP is exact:

```
J(S, l) = min( C_fail(l),  min_{c ∉ S} [ d(l, c) + q(S, c) · J(S ∪ {c}, c) ] )          J(V, l) = C_fail(l)
q(S, c) = 1 − p_c                              (independent outcomes)
q(S, c) = 1 − p_c / (1 − Σ_{m ∈ S} p_m)          (exclusive outcomes: one named room is meant)
```

- Complexity is O(n² 2ⁿ): about 9 ms for n = 12 on the laptop CPU with the subsets of one size processed as one array operation. Sets are cut to the 12 most probable members (larger sets have normally been reduced by clarification).
- Greedy rules (nearest-first, highest-p first, best p/d ratio) are optimal only on special topologies. They are the baselines in docs/09 §5.

### 6.3 Closed-loop verification and replanning
1. When the user is within 6 m of the current target and the target is in view, the app captures a frame.
2. It runs on-device OCR for "CLOSED", "OUT OF ORDER", hours on boards, and similar. It also sends the frame and a templated yes/no question to the server VLM (e.g., "Is there a working printer / an open counter visible?").
3. The outcome updates `p_c` by Bayes' rule, using the verifier's measured sensitivity/specificity (§9): `p_c ← P(sat | o) = p_c·P(o|sat) / [p_c·P(o|sat) + (1−p_c)·P(o|¬sat)]`.
4. If the posterior falls below 0.2, the target is marked failed and the DP is re-solved from the current location over the remaining candidates. If a "no" leaves the posterior at 0.2 or more, the verifier is too weak to decide and the person is asked with one tap. For a named room the person reads the door plate, so no verifier is needed.
5. The user can always override ("this works" / "not this one"). Overrides are logged as labels.
6. The verification service applies steps 3 and 4 and answers with the step (arrived, ask, next place); the phone then sends the need again from its position, leaving out the places already tried, and the need service solves the DP over the rest (D-0205).

### 6.4 End-to-end outcome guarantee (verifier-aware)
**Why a simple union bound is not enough.** Suppose the user walks the planned order and verification's false-negative rate on true satisfiers is ε_v. A union bound `P(success) ≥ 1 − α − ε_v` looks natural, but it ignores two effects:
1. **Verifier false positives:** the user stops at a non-satisfying place because the verifier wrongly said "yes".
2. **Selection effects** of the stop rule.

**Certified procedure (Learn-then-Test).**
- Treat the conformal parameter (λ, t) and the verifier's accept threshold τ_v as a joint parameter θ.
- Define the bad outcome B as: "the user ends at a non-satisfying place, or exhausts the set without satisfaction".
- For each θ on a grid, estimate the risk `R(θ) = P(B)` by **replaying calibration needs through the full sequential procedure**: the set, the clarifying question, the DP order, and recorded or simulated verification outcomes drawn from the measured verifier confusion matrix. The set parameter t is the Mondrian PAC threshold at a level on a grid, fitted on `D_cal1`. A need that nothing can satisfy at that time is bad only if the search ends at a non-satisfying place.
- Apply Learn-then-Test (Angelopoulos et al.) with family-wise error control: settings are ordered by their replayed risk on `D_cal1` and tested in that order on `D_cal2` with binomial p-values (fixed-sequence testing). The output is the set of θ certified to satisfy `R(θ) ≤ α_out` with probability ≥ 1 − δ.
- Among certified θ, pick the one with the smallest expected walking cost.

**Practical margin.** Certification is conservative. In the prototype, α_out = 0.15 was certifiable with 800 replayed needs, and every certified setting held on fresh data (realized risk 0.097-0.128). Choose α_out with this margin in mind, and collect enough calibration needs.

**What this gives.** A **navigation-outcome guarantee** for the whole closed loop (grounding → search → verification), not just for the candidate set. The empirical outcome rate is reported against the certified level (docs/09 §5.3). A **one-tap user confirmation** at arrival is a cheaper alternative that removes verifier false positives from the bound (the user is the final judge). It is used as an ablation.

---

## 7. Hypothesis-robust guidance and reliability-aware routing

### 7.1 Common-prefix guidance under an ambiguous belief
When the belief is not committed, the system computes for each component j with `w_j ≥ 0.1` the route `r_j` from its place `ρ_j` to the target. It then expresses each route **egocentrically**: a sequence of (turn angle relative to the current heading, straight distance) steps in the ARCore frame A, using component j's yaw.

The **longest common prefix** is found with tolerances: turn angles within ±30°, distances within ±25% or 3 m.
- If the prefix is at least 4 m long, the system issues it as guidance ("Walk straight about 15 m to the junction"). It is drawn as an **A-frame (ARCore-anchored) cue**, which stays correct under every live hypothesis.
- Disambiguation (§4) runs in parallel.
- If there is no common prefix, the system triggers the active prompt immediately.

**Why it matters.** In identical corridors on different floors, the first 10-30 m of the route is often identical. The user can start moving at once, and the walk itself produces disambiguating views.

**Information-seeking common prefix (unifies §4 and §7.1).**
1. Among all prefixes valid under every live hypothesis (the longest prefix and its shorter truncations, plus alternative valid first segments when several routes tie within 10% length), pick the one maximizing the expected information gain per metre of its predicted views. The predicted views come from `L(n,b)` and the discriminative text anchors seen along the prefix, scored with the §4.3 observation model.
2. Walking then *is* the disambiguation action. A camera prompt is needed only when no valid prefix offers enough information.
3. Robots share prefixes across hypotheses about *other agents'* intent (contingency games / branch MPC). We found no use for human instructions under self-localization ambiguity (novelty audit, N7b and angle 2).

### 7.2 Turn-aware, reliability-aware routing
- **Search space.** Plain per-edge Dijkstra cannot charge for turns, because a turn cost depends on two consecutive edges. Routing runs A* over the **line graph**: states are directed edges `(u→v)`. A transition `(u→v) → (v→w)` costs `len(v,w) + λ_turn · τ(∠uvw) + λ_floor · 1[floor change] + λ_rel · risk(v,w)`.
  - τ is 0 for straight, 1 for a 90° turn, 1.5 for a U-turn.
  - Floor changes use stairs or lift edges, subject to accessibility filters (step-free mode removes stairs).
- **Reliability term (optional, ablated in docs/09).** `risk(v,w) = 1 − L̄(v,w)` is the mean localizability along the edge. Its weight `λ_rel` is chosen so that the reliable route is at most 10% longer. The aim is to cut wrong-turn and lost-localization events.
- **Heuristic.** Euclidean distance on the floor plus a floor-change lower bound.

### 7.3 Off-route detection
The user is off-route if the cross-track distance from the camera to the active route polyline exceeds 3 m for more than 3 s, **or** the along-track progress decreases by 5 m (walking the wrong way). Hysteresis prevents oscillation. On an off-route event the system replans from the belief.

---

## 8. The dual-belief decision layer

At about 2 Hz the guidance policy reads the **pose belief** b (§3) and the **need belief**: the set `C(q)` with `p_c` and the DP plan. It then picks one of five actions:

| Condition (evaluated in order) | Action |
|---|---|
| Belief empty / never localized | **Initialize**: ask the user to slowly pan; send priority queries |
| `H(w) > 0.5` bit **and** best `IG/cost > θ_IG` | **Disambiguate**: active prompt (§4) |
| Not committed, common prefix ≥ 4 m | **Robust-guide**: prefix instruction (§7.1) |
| Committed | **Guide**: world-locked route ribbon, turn arrows, distance (§7.2-7.3) |
| Near current candidate (< 6 m, in view) | **Verify**: §6.3; on failure, replan |
| `|C(q)| > K_max` before departure | **Ask**: clarifying question (§5.3) |

This myopic, rule-ordered policy is deliberately simple, so it is transparent and easy to test. A value-of-information comparison of "disambiguate now" versus "walk the prefix" is the stretch extension (docs/03 §4).

---

## 9. Calibration of every probability

Every probability above is calibrated on held-out data, and calibration quality is reported with reliability diagrams and ECE in docs/09:

| Quantity | Model | Data |
|---|---|---|
| `π_i`: fix correctness | Logistic regression (or isotonic) on φ_i | Relocalization of held-out mapping-session frames with pseudo-GT |
| PnP covariance inflation | Scalar factor fitted so that NEES ≈ 4 | Same |
| OCR reliability ε_ocr, ε_mis | Frequencies | Held-out frames with anchor ground truth |
| Wi-Fi kernel τ | Max-likelihood | Held-out scans |
| β, γ (observation model) | Max-likelihood on prompt outcomes | Pilot sessions |
| Need scores `s̃` | Logistic calibrator on LLM log-odds + features | `D_train` split (disjoint from `D_cal`) |
| Conformal threshold `q̂` | Split conformal (Mondrian per need class) | `D_cal` |
| Verifier sensitivity/specificity | Frequencies | Labelled verification frames |
| Fused floor posterior (cue weights β_k + temperature/isotonic) | Log-linear fusion + recalibration (§3.4d) | Held-out sessions (S2, Q-dev) |
| Search-cost trade-off λ* | Selection on `D_cal2` (§5.3b) | `D_cal2` (disjoint from `D_cal1`) |
| End-to-end outcome parameters θ = (λ, t, τ_v) | Learn-then-Test certification (§6.4) | Replayed calibration needs + verifier confusion matrix |

**Data hygiene.** The splits are by *session* for localization and by *need template and annotator* for intent, so that no leakage inflates coverage.
