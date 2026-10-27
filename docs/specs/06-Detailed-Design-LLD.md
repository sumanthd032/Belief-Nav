# 06: Detailed Design (Low-Level Design)

This is the implementation-level specification for BeliefNav. Algorithms are defined in `docs/07`. Mapping-side products are defined in `docs/08`. Everything here is meant to be directly implementable by the team (with Claude Code) and testable with fixtures.

---

## 1. Repository layout (monorepo)

```
Belief-Nav/
├── apps/
│   ├── android/                  # Kotlin app (user + capture + study modes), Gradle multi-module
│   │   ├── app/                  # Compose UI, navigation, DI, accessibility modes
│   │   ├── core-contracts/       # pure Kotlin/JVM: phone config objects + hash, API/event-log/bundle models
│   │   ├── core-frames/          # pure Kotlin/JVM: SE(3)/4-DoF math, axis conventions, ClockMap (+ unit tests)
│   │   ├── core-map/             # pure Kotlin/JVM: bundle loader and building lookups (floors, places, anchors, walkable space)
│   │   ├── belief/               # pure Kotlin/JVM: 4-DoF EKF, GMF filter, evidence models, integrity state
│   │   ├── active/               # pure Kotlin/JVM: information-gain disambiguator
│   │   ├── routing/              # pure Kotlin/JVM: line-graph A*, common-prefix guidance, off-route
│   │   ├── decision/             # pure Kotlin/JVM: dual-belief decision layer (docs/07 §8)
│   │   ├── replay/               # JVM command-line runner: feeds event logs through the engine modules
│   │   ├── ar/                   # ARCore session, frame ring buffer, renderer (OpenGL ES 3)
│   │   ├── need/                 # need UI, verification controller
│   │   ├── capture/              # mapping-session recorder
│   │   ├── net/                  # API client, retries, map-version pinning
│   │   └── studylog/             # event logging, replay hooks
│   └── map-studio/               # Map Studio: React + TS + Three.js web app to review, annotate and publish maps
├── server/
│   ├── beliefnav_core/           # frames (same tests as Android), schemas (Pydantic), calibration toolkit
│   ├── api/                      # FastAPI app: /v1/localize /v1/need /v1/verify /v1/bundle /v1/studio
│   ├── localization/             # retrieval, place clustering, matching, gravity-checked PnP, calibration
│   ├── need/                     # expansion, retrieval, scoring, conformal, DP planner
│   ├── verify/                   # VLM + OCR verification
│   ├── mapping/                  # docs/08 pipeline (CLI: beliefnav-map <stage>)
│   ├── sim/                      # synthetic buildings, scenario and event-log generators
│   └── eval/                     # benchmarks, metrics, plots, statistical tests
├── schemas/                      # JSON Schemas for bundles, event logs + OpenAPI spec (versioned)
├── fixtures/                     # synthetic mini-building + golden queries + golden frame transforms (CI)
├── tools/                        # repo tooling: hooks, style checker, system monitor, server setup scripts
├── design/                       # brand assets (logo, colours) and UI references
└── docs/specs/                   # this specification set
```

**Rules.**
- Frame math is implemented once per language (`core-frames`, `beliefnav_core.frames`). Both implementations are tested against the **same** golden JSON fixtures.
- The phone-side algorithms (`core-contracts`, `core-frames`, `core-map`, `belief`, `active`, `routing`, `decision`) are **pure Kotlin/JVM modules with no Android dependency**. The same code runs in the app, in unit tests on any laptop, and in the `replay` runner that evaluates recorded or simulated sessions. Python never re-implements them; it generates scenarios and analyses the runner's output.

---

## 2. Data models

### 2.1 Pose and belief (shared)
The models below are implemented in `beliefnav_core.schemas` (Python) and `core-contracts` (Kotlin), exported as JSON Schemas to `schemas/`, and checked on both sides against the example payloads in `fixtures/payloads`. JSON style: snake_case keys (frame-named matrices keep their names, such as `T_A_Cgl`), upper-case enum strings, matrices flattened row by row, optional fields left out when empty, unknown fields rejected.

```text
Pose4  { tx, ty, tz: f64, yaw: f64 }                     # T_{M←A}, +y up
Gaussian4 { mean: Pose4, cov: f64[16] }                 # 4x4, row by row
Hypothesis { id: u32, comp: Gaussian4, weight: f64, floor: i32, place_node: str,
             born_ts: i64, last_support_ts: i64, source: enum{SERVER, LIFT_REINIT, USER_TAP} }
BeliefSummary { hypotheses: [Hypothesis] (≤6), entropy_bits: f64, committed: bool,
                committed_id: u32?, integrity_flag: enum{OK, AMBIGUOUS, DEGRADED, LOST},
                horizontal_error_m: f64? }   # protection level, docs/09 §3.6
```

### 2.2 Localization request / response
```text
LocalizeRequest (multipart):
  image: JPEG. Routine: the ARCore CPU image (640×480 by default). High-res (prompted / OCR / low-texture):
         a ≈1080p camera-texture readback, sent at ≤ 1600 px long side (docs/06 §6.2)
  meta: {
    map_version: str, device_id: str, request_id: uuid, priority: enum{NORMAL, ACTIVE, COLD},
    t_ns: i64,                       # ARCore Frame timestamp
    intrinsics: {fx, fy, cx, cy, w, h},     # rescaled to the sent image size
    T_A_Cgl: f64[16],                # ARCore camera pose at t_ns (row-major)
    gravity_Cgl: f64[3],             # unit gravity in the C_gl camera frame (from T_A_Cgl)
    ocr: [{text, conf, box:[x0,y0,x1,y1]}],   # optional, on-device
    wifi: [{bssid_hash, rssi, freq, age_ms}]?,   # optional
    prior: { floors: [i32], places: [str] }?,    # optional restriction from belief
    previous_request_id: uuid?       # previous fix, for the VIO-consistency score (§3.3)
  }

LocalizeResponse:
  { request_id, map_version, latency_ms: {retrieval, matching, pnp, total},
    hypotheses: [ {
        T_M_Ccv: f64[16], cov6: f64[36],      # cov6: (x, y, z, rx, ry, rz) = camera position in M
                                               # and a small rotation about the M axes, row by row
        floor: i32, place_node: str,
        inliers: i32, inlier_ratio: f64, retrieval_sim: f64, alias_margin: f64,
        reproj_px: f64, p_correct: f64 } ]  (≤5, sorted by p_correct),
    reason: enum{LOW_TEXTURE, NO_OVERLAP}?,    # given when hypotheses is empty (§3.4)
    calibrator: { p_correct_version: str, prior_correct: f64 }? }
        # the fitted p_correct calibrator and the base rate of its training data;
        # the belief reads p_correct against that rate (docs/07 §3.3, D-0158).
        # Absent when p_correct is the uncalibrated prior.
```

### 2.3 Scene graph node (server; public subset ships in the bundle)
```text
SceneNode {
  id: str, kind: enum{FLOOR, AREA, ROOM, OBJECT, POI},
  parent: str?, floor: i32, xyz: f64[3], extent: f64[3]?, nav_node: str,
  label: str, aliases: [str], caption: str, affordances: [str],
  text_anchor_ids: [str], class_hist: {label: count}, n_obs: i32,
  best_view: {keyframe_id, box}?, embedding_idx: i32,
  knowledge: { hours: [{days:[1..7], open:"HH:MM", close:"HH:MM"}]?,
               timetable_id: str?, services: [str], access: enum{PUBLIC, STAFF, RESTRICTED},
               availability_prior: f64? },
  verified: bool, verified_by: str?, updated_at: iso8601 }
```

### 2.4 Navigation graph
```text
NavNode { id, floor, xyz, kind: enum{CORRIDOR, JUNCTION, DOOR, POI, STAIRS, LIFT, ENTRANCE}, scene_node: str? }
NavEdge { id, u, v, length_m, bidirectional: bool, accessible: bool, width_m: f64,
          floor_change: i32, kind: enum{WALK, STAIRS, LIFT, RAMP}, L_mean: f64 }
```

### 2.5 Need request / response
```text
NeedRequest  { request_id: uuid, map_version, text, lang: "en"|"kn"|..., time_local: iso8601,
               belief: [{place_node, floor, weight}] (the belief's places and weights; empty when the phone does not know where it is yet), constraints: {step_free: bool, avoid_stairs: bool},
               alpha: f64 = 0.1, clarification_answer: str? , session_id,
               tried: [scene_node] = [] }   # places of this search already tried; set and plan leave them out
NeedResponse { status: enum{OK, CLARIFY, EMPTY},
               clarifying_question: str?, options: [str]?,
               candidates: [{ scene_node, name, floor, s_semantic, a_avail, p_satisfy,
                              explanation, dist_m }],
               conformal: { alpha, qhat, set: [scene_node], need_class: str }?,   # present when status = OK, except for named places
               plan: { order: [scene_node], expected_cost_m, fallback: scene_node }?,   # present when status = OK
               request_id: uuid }
```
The phone sends the belief of its guidance when it is at most `NeedFlowConfig.belief_max_age_s` old, else an empty belief (D-0204). With an empty belief the service plans from a typical start (docs/07 §6.1), reports `dist_m` as 0 and leaves distances out of the explanations; the phone sends the same need again with its live belief once guidance commits a position, and follows the new order.

### 2.6 Verification
```text
VerifyRequest  { request_id: uuid, map_version, scene_node, question_template: enum{OPEN, PRESENT, WORKING, FREE_SEAT}, image: JPEG, ocr: [...],
                 prior: f64? }   # the place's p_satisfy in the plan being followed
VerifyResponse { request_id: uuid, p_yes: f64, answer: enum{YES, NO, UNSURE}, evidence: str,
                 next: enum{ARRIVED, ASK, NEXT}, p_after: f64? }
```
The server takes the step of docs/07 §6.3 with the same function the evaluation replays (`beliefnav_need.verify.next_step`), so the live loop is the certified one: YES gives `ARRIVED`, UNSURE gives `ASK`, NO gives `ASK` while the posterior `p_after` stays at `NeedConfig.replan_threshold` or more and `NEXT` otherwise (D-0205).

### 2.6b Feedback and map change flags
```text
POST /v1/feedback  FeedbackRequest { request_id: uuid, map_version, kind: enum{ARRIVAL, SURVEY},
                                     place: scene_node?, question_template: enum{OPEN, PRESENT, WORKING, FREE_SEAT}?,
                                     answer: enum{WORKS, DOES_NOT_WORK}?,               # ARRIVAL: required
                                     consent: bool = false, ease_rating: 1..5?, directions_rating: 1..5?,
                                     changes: [enum{PLACE_MOVED_OR_CLOSED, PATH_BLOCKED, NAME_OR_SIGN_WRONG}]? (empty: "No"),
                                     suggestion: str? (at most FeedbackConfig.suggestion_max_chars) }   # SURVEY: consent true, at least one answer
  -> 204; 404 unknown map version; 409 MapVersionConflict when not the current version; 422 a field that does not match the kind
GET /v1/studio/buildings/{building_id}/feedback?map_version=V  -> FeedbackReport (Map Studio, every role; default: the current version)
```
The phone sends an `ARRIVAL` record for each "Works" or "Does not work" (and Yes or No) at a place of a need's plan, and a `SURVEY` only after the person agreed on the feedback page (UX.md 5.6a). Neither carries a device identifier. The server appends each record to `$BELIEFNAV_DATA/feedback/<building_id>/<day>.jsonl` with the UTC day only, and counts every localization query per map version and area in `loc_<day>.json`: the area is the place node of the best answer, else of the best retrieved keyframe, and a query without an answer counts as a failure. Day files older than `FeedbackConfig.retention_days` (90) are deleted. For one map version, a place is flagged for an edit when its "Does not work" answers reach `place_min_failures` and `place_failure_share` of its answers, and an area is flagged for a re-scan when its queries reach `area_min_queries` and their failures `area_failure_share`; the flags are counts against these thresholds, not probabilities. Map Studio lists the flags with place names (a node without a place takes the nearest place of its floor), the rating means and counts, how many visitors named each change or answered "No", and the reports that name a change or carry a suggestion. A new map version starts with no flags, so a fix published from Studio clears them (S14.8, D-0221).

### 2.6a Buildings and bundles
```text
GET /v1/codes/{code}                    -> LocationCode { code, building_id, name }; 404 for an unknown or retired code
GET /v1/buildings/{building_id}         -> BuildingInfo { building_id, map_version, floors: [int], bundle_bytes, bundle_sha256 }
GET /v1/buildings/{building_id}/bundle  -> application/zip, the client bundle <building_id>_<map_version>.bnav
    ?map_version=V                         409 MapVersionConflict when V is not the current version
```
The server reads the map store `$BELIEFNAV_DATA/maps/<building_id>/<version>/` (docs/08 §9), where the file `current` names each building's current version. An unknown building gets `404`. The app compares `bundle_sha256` with the downloaded file, unpacks it and loads it with `BundleLoader`, which checks every file against the bundle manifest. A location code (option A, `PRODUCT.md`, D-0185) is 4 to 12 letters and digits, compared without case, spaces or dashes; it resolves to a `building_id` and the building's display name through `codes.json` in the map store, managed with `python -m beliefnav_api.codes set CODE BUILDING_ID --name NAME`, `list` and `retire CODE`. A QR poster holds `beliefnav://code/CODE`.

### 2.7 Authentication
Every route except `/healthz` requires the header `X-API-Key: bn_<key id>_<secret>`, a per-device key issued on the server (`python -m beliefnav_api.keys issue --device NAME`) and revocable at any time (`revoke KEY_ID`, effective at the next request). The server stores only the SHA-256 of each secret, in `~/.config/beliefnav/api-keys.json` (mode 600, outside git). A missing, wrong or revoked key gets `401` with the same message, checked before any request body is read. The key travels inside the project's TLS, whose certificate the app pins (D-0088, D-0089). Off the campus Wi-Fi it travels through the quick tunnel instead, inside Cloudflare's TLS, which the app checks against the system trust store; `/healthz` reports the tunnel's address as `tunnel_url` while it runs, and requests that came through the tunnel get `403` for Map Studio (D-0227).

---

## 3. Server: Localization Service

### 3.1 Startup
Load for each published map version: the global descriptor matrix (`[K x D]` fp16 on GPU), keyframe metadata, the local features of every keyframe (preloaded into memory as fp16, `preload_local_features`), the 3D point table (stray points removed, `beliefnav_core.points`), the LightGlue model, the calibrators and the floor and place index. Calibrators live in `$BELIEFNAV_DATA/localization/<map_version>/calibrators` (`p_correct.json`, `cov_inflation.json`); a version without both files is refused with HTTP 503 (`require_calibrators`, D-0155). A Map Studio publish copies the base version's calibrators to the new version, because it keeps the base's keyframes, and a Studio roll-back carries them the same way when the target comes from the same reconstruction (it refuses with HTTP 409 otherwise, D-0160); a new mapping run needs a fresh fit. Versions that are no longer current are unloaded. `/healthz` lists every current or loaded version with its calibrators. The models run one warm-up query before the service reports ready.

### 3.2 Pipeline per request (target at most 150 ms server-side at p50)
1. **Decode and undistort** if the device reports distortion (ARCore intrinsics are pinhole for the CPU image).
2. **Global descriptor** of the query (MegaLoc), cosine scores against all K keyframes (exact matmul on GPU), top 30 (`retrieval_top_k`).
3. **Place clustering.** Group the top 30 by (floor, place node) and keep the best 4 clusters (`max_clusters`), **always including the best cluster of every floor that appears in the top 30**. This keeps the alternative-floor hypothesis alive by design.
4. **Local matching.** ALIKED features of the query against the best 2 keyframes of each cluster (`keyframes_per_cluster`). All pairs go through LightGlue in one batched call, padded to the longest keypoint list with a per-pair mask. Shapes change with every photo, so the matcher is not compiled and cuDNN autotuning is off (E-09-02). Correspondences become 2D-3D through the keyframes' point IDs.
5. **Gravity-checked PnP.** pycolmap `estimate_and_refine_absolute_pose` (LO-RANSAC with P3P, then non-linear refinement on the inliers), reprojection threshold 4 px at 640 px width (scaled with image size), at most 1,000 iterations. The result is checked against `gravity_C` from the request with the docs/07 §2.4 tilt gate (tilt above 4 deg: reject).
6. **Covariance.** `cov6 = sigma^2 (J^T J)^-1` from the refined pose, with sigma = median absolute residual x 1.4826, then multiplied by the fitted inflation factor `k` (mean held-out 4-DoF NEES of 4, E-09-05).
7. **Features and calibration.** Compute `phi` (docs/07 §3.2) per hypothesis: log inliers, inlier ratio, retrieval similarity, `alias_margin` (best same-floor score minus best other-floor score), median reprojection error and gravity error. Then `p_correct = calibrator(phi)`, a logistic fitted per map version (D-0150, D-0154).
8. **Merge and return.** Hypotheses within 1 m and 10 deg are merged. Return those with `p_correct` at least 0.05 (at most 5), plus timings.

**Priority handling.** `COLD` and `ACTIVE` requests go first. `NORMAL` requests from the same device are coalesced: only the latest is processed, and a replaced request is answered with **HTTP 410** ("replaced by a newer request of this device"), so the phone stops waiting for it and does not read it as an empty result (D-0152).

### 3.3 Verification add-ons and low-texture fallback
- **Doppelganger score:** evaluated as a feature of `phi` and not used, because it did not beat the inlier count (E-06-07, D-0151).
- **VIO-consistency score:** consecutive fixes from the same device must agree with the ARCore relative motion (Mahalanobis). This is computed on the phone, but the server also receives the previous fix's id so it can report consistency.
- **Low-texture fallback** (`fallback_enabled`, off by default, D-0151): when the best cluster has fewer than 30 inliers, dense matching with **RoMa v2** (MIT) against the top 3 keyframes. Matches are lifted to 3D through the keyframes' stored ARCore depth (`fallback_method = "depth"`, depth exported per map version into `$BELIEFNAV_DATA/localization/<map_version>/depth`) or by snapping to the nearest keyframe keypoint with a 3D point (`"snap"`), then fed to the same gravity-checked PnP. On our floor it rescued 2 of 15 answers and cost about 2 s per request (E-09-04).

### 3.4 Edge cases
- No cluster has ≥ 15 inliers even after the fallback: return an empty list with `reason` set to `LOW_TEXTURE` or `NO_OVERLAP`. The phone then down-weights per `p_D` (docs/07 §3.3) and may trigger an active prompt.
- `map_version` mismatch: HTTP 409 with the current version. The app downloads the new bundle before continuing.

---

## 4. Server: Need Service

1. **Parse and normalize** the input (language detection; Kannada → English via the LLM if needed).
2. **Expand.** LLM prompt → JSON list of ≤ 8 affordance phrases. Cached by normalized text.
3. **Retrieve.** Embed the original text plus the expansions, take the max-similarity over node texts, top-40. Add **mandatory recall nodes**: any node whose text anchors or name fuzzily match a named entity in the query (e.g., "Dr. Rao's cabin").
4. **Score.** Batched yes/no prompts to vLLM (temperature 0, `logprobs=5`): "could this place satisfy the need when it is open and working?". `s = softmax(logit_Yes, logit_No)`. The prompt template is versioned (docs/09 reports results per template version).
5. **Calibrate** with `s̃ = calibrator(s, sim, overlap)`.
6. **Availability.** `a_c` from hours and timetable at `time_local`, the knowledge priors, and recent verification outcomes (a decaying cache, so a "printer broken" report persists for N hours). `p_c = s̃ · a_c`.
7. **Conformal** (Mondrian by need class, chosen by a small classifier on the query): `C = {c : 1 − p_c ≤ q̂_class(α)}`. If `|C| > 6`, generate a clarifying question; if `|C| = 0`, use the help-desk fallback.
8. **Plan.** All-pairs nav-graph distances among {belief places ∪ C ∪ fallback} (cached per map version), then the DP of docs/07 §6.2.
9. **Explain.** Short template-based explanations from the node fields (no free-form LLM text, so it cannot hallucinate): "Library 2F · has 2 printers · open till 8 pm · 120 m".

---

## 5. Server: Verification Service
- **Inputs:** a frame plus a candidate. Crop to the region where the candidate's best view is expected, if the pose is committed; otherwise use the full frame.
- **Processing:** the VLM is asked a templated yes/no question (`OPEN`, `PRESENT`, `WORKING`, `FREE_SEAT`), with log-prob scoring, combined with OCR keyword rules ("CLOSED", "OUT OF ORDER", "NO ENTRY").
- **Output:** `p_yes`, after applying the verifier calibration (docs/07 §9).

---

## 6. Android app: modules and threads

| Thread / coroutine scope | Work | Rate |
|---|---|---|
| GL render thread | ARCore `session.update()`, rendering, pose ring-buffer push | 30 Hz |
| Frame worker (Dispatchers.Default) | CPU image acquire → (a) OCR every 500-1000 ms, (b) JPEG encode for queries | event-driven |
| Network (Dispatchers.IO) | `/localize`, `/need`, `/verify`; ≤ 1 in-flight `/localize` per priority | event-driven |
| Belief loop | Filter predict (ARCore odometry), evidence updates, decision layer | 10 Hz (predict), on-event (update) |
| Sensors | IMU/accelerometer listener for motion events; Wi-Fi scan requests | 100-200 Hz / throttled |

The belief loop is one engine thread fed by `LiveEngine` (module `decision`): it turns camera frames into `ar_pose` events at least `LiveConfig.pose_period_s` (0.1 s) apart, plus every tracking change and every query frame, and adds `localize_sent`, `localize_result` and user actions with the time of the newest frame, so event times never decrease. This is the same event stream `beliefnav_eval.session_replay` builds from a recording, so a live session and its replay feed the engine alike. With the Developer switch "Save guidance event logs" on, the input goes to `reports/<kind>-<model>-<time>-events.jsonl` (and the engine's output to `-trace.jsonl`) for the replay runner. The Developer **home rehearsal** swaps the server for a stand-in that places the phone at a chosen map place and answers each query from the ARCore track (`RehearsalConfig`), so guidance, AR and cues run off campus with every answer simulated.

### 6.1 Frame ring buffer
Stores the last 3 s of `(t_ns, T_A_Cgl, image intrinsics, texture intrinsics, trackingState)` at 30 Hz. It does **not** store `Image` objects: ARCore throws `ResourceExhaustedException` when an app holds too many.

Each acquired CPU image (`YUV_420_888`) is converted or encoded in the same frame and **closed immediately**, respecting row/pixel strides. At most 3 encoded candidate JPEGs are kept. A query always uses the pose stored under **the same `t_ns` as its image** (docs/07 §1). Images are unrotated (sensor orientation): pass the rotation to ML Kit, and keep PnP in the unrotated frame with matching unrotated intrinsics.

### 6.2 Query scheduling policy and two-tier capture
**Two-tier capture.**
- *Routine* queries use the ARCore CPU image: 640×480 by default, or a higher-resolution CPU-image config if the A56 offers one (gate G1, docs/16).
- *High-resolution* reads are taken **on demand only**. Sign reading uses the full CPU image (1920×1080 on the A56, E-04-01), at most once a second while raised and once when an active prompt is aligned. The aligned prompt's `/localize` request goes at the routine size, because the `p_correct` calibrators are fitted on routine queries (D-0192). A high-resolution query, and the low-texture fallback, use the camera-texture readback below once calibrators are fitted on such queries:
  1. Render the `GL_TEXTURE_EXTERNAL_OES` camera texture into an RGBA FBO with a `samplerExternalOES` shader.
  2. Read it back **asynchronously through a PBO** (GLES 3.0), mapping it one frame later. A synchronous `glReadPixels` would stall the pipeline and drop frames, which hurts ARCore tracking.
  3. JPEG-encode the frame on a worker thread.
- High-resolution frames are paired with the ARCore pose of the same timestamp and with **`Camera.getTextureIntrinsics()`** (not the image intrinsics).

Send `/localize` when any of these hold, subject to at most 1 in-flight request and a minimum gap of 1 s:

| Trigger | Priority |
|---|---|
| Cold start | `COLD` |
| Belief not committed | `NORMAL`, every 1.5 s |
| Committed, routine refresh | every 6 m walked or 8 s |
| After stairs/lift event | `COLD` |
| Tracking back after a loss (phone raised from a pocket) | `COLD` |
| Active-prompt alignment achieved | `ACTIVE` |
| Off-route event | `NORMAL`, immediate |

**Frame quality gate before sending:** ARCore `TRACKING`, angular speed < 60°/s, blur score above a threshold, not facing the floor or ceiling (pitch within ±35°).

### 6.3 Belief filter implementation
Implements docs/07 §2-3 with `J ≤ 6`, double precision, and 4×4 matrices (EJML or hand-written).
- **Clock conversion (mandatory).** ARCore's `Frame.getTimestamp()` has an undefined time base. `SensorEvent.timestamp` uses `elapsedRealtimeNanos` (which includes deep sleep). Test T4 names the clock ARCore uses on each phone (`ClockConfig.arcore_clock`): on the Galaxy A56 it is the boot clock, so sensor times are already in the ARCore base and only the measured offset is added (E-04-03, D-0071).
  - Sample `(SystemClock.elapsedRealtimeNanos(), System.nanoTime())` pairs at session start and every 60 s, so phones whose ARCore uses the monotonic clock can be converted, and so T4 can name the clock.
  - Validate with gyro vs. ARCore rotation-rate cross-correlation; the residual must be < 5 ms (test T4, docs/17).
  - `ClockMap` (`core-frames`, package `org.beliefnav.frames.clock`) passes boot-clock times through when `arcore_clock` is `BOOTTIME`. For `MONOTONIC` it interpolates the offset `elapsedRealtimeNanos - nanoTime` linearly between pairs, so slow drift is followed, and extrapolates along the nearest segment for up to 120 s. An offset step above 1 ms between two pairs means the device slept; times in that interval are marked ambiguous and are not paired with ARCore data. A constant ARCore offset (0 until T4 measures it) is added at the end. All values live in `ClockConfig`.
- **Anchor-relative alignment.** Create an ARCore `Anchor` every ~10-20 m walked, and express the 4-DoF alignment relative to the most recent anchor. ARCore refines its world model over time, and anchors track those refinements. Detect ARCore pose jumps (IMU-vs-ARCore inconsistency) and inflate Q.
- **Text evidence:** match OCR strings against `text_anchors.json` (a hash map by normalized text, plus a BK-tree for fuzzy lookup).
- **Wi-Fi evidence:** `wifi_fp_summary.bin` (per place: top-20 BSSID means/σ). This is optional, and the module is disabled if the file is absent.
- **Motion events:**
  - **Stairs and lifts** come from the tracked ARCore height (`MotionDetector` in `belief`, fed by `LiveEngine`, so the events enter the event log): an episode of at least 2.2 m within 60 s, joined across landings, is a lift when its peak vertical speed reaches 0.7 m/s, else stairs (docs/07 §3.4c, E-11-01). After a lift the hypotheses restart at the doors of the shaft ridden. A long tracking loss gives no event (no barometer); answers and the floor question carry it.

### 6.4 Rendering, glance mode and thermal adaptation
The app's own OpenGL ES 3 renderer (`ArRenderer`, the one that draws the camera background and owns the ARCore session) draws the world-locked route meshes after the camera image, all under one transform `T̃_{A←M} = T̃_{M←A}⁻¹`, the rate-limited correction of docs/07 §2.5 (D-0182). The decision event carries that transform (`render_T_M_A`); the app turns each decision into a route scene (`arScene`: ribbon in M, or chevrons in A) and the renderer meshes it once per change. The distance label is Compose text placed each frame where the renderer projects the label point. Sizes and fades live in `RouteStyle` (part of `ArConfig`).

**Glance mode (default).** Users are not expected to hold the phone up for a whole route.
- World-locked AR is shown when the phone is raised, at decision points, and on demand. The app reads how the phone is held from the camera (`GlanceTracker`, `GlanceConfig`): raised at a view pitch of -35 degrees or more, lowered at -45 or less (the state holds in between, and must hold 0.3 s to raise and 1 s to lower), away after 2 s without tracking. Lowered or away, the AR layer is hidden and a large arrow with the distance (or "Raise the phone to continue") sits over the camera.
- Between decision points, guidance uses **audio (TTS) and haptic** turn cues. Speech follows `shouldSpeak`: a new state, kind or direction of instruction, the turn coming within 5 m, the turn itself, and the distance again after every 10 m walked, never every metre.
- When the phone is lowered, ARCore usually keeps tracking if the camera sees the floor. When it is pocketed or occluded, the belief is inflated, an optional step + gyro dead-reckoning bridge covers ≤ 20-30 s, and the app relocalizes as soon as the phone is raised (test T7, docs/17).

**Thermal-adaptive policy.** Monitor `PowerManager.getCurrentThermalStatus()` and `getThermalHeadroom()`. In live guidance the phone reads signs on its own thread from the full camera image (high resolution) at most once a second while raised and tracking, and every read, empty or not, goes to the engine as an `ocr` event (`GuideConfig`). As headroom drops:
1. Lower the OCR rate (1 → 0.3 Hz).
2. Lower the routine query rate.
3. Turn Depth occlusion off.
4. Lower the render resolution.

In the app, steps 1 and 2 apply from thermal status moderate (`GuideConfig`: a read every 3.3 s, routine query periods doubled; triggers are never slowed). Depth is off by default, so step 3 has nothing to turn off. Step 4 is not built: at the full guidance load the A56 stayed at status none with flat headroom (E-10-12).

The app always caps at 30 fps, uses a dark UI, and is not charged during use.

| Element | Specification |
|---|---|
| **Route ribbon** | Polyline 5 cm above the floor, 0.35 m wide, arrows every 2 m, fading beyond 25 m |
| **Turn arrow** | At the next decision node |
| **Uncertainty encoding** | Ribbon width and opacity scale with the committed component's horizontal σ. When not committed, the ribbon is replaced by the **egocentric prefix cue** (a chevron path anchored in A, starting at the user) |
| **Occlusion** | **Off by default** (thermal cost on depth-from-motion devices). When enabled near decision points: the ARCore Depth API texture in the fragment shader shows hidden route parts as a dashed "through-wall" hint for at most 3 m, then culls them. Distance-only culling is never used, because it would still draw arrows through walls |
| **Prompts** | Off-screen indicator arrow plus text chip, with a haptic tick on alignment |
| **Minimap** | Floor raster with belief ellipses (one per hypothesis, opacity = weight) |

### 6.5 Need UI
- Text field and mic button (Android `SpeechRecognizer`, on-device where available).
- Results list: name, floor, distance, probability badge ("likely" / "possible"), open/closed, explanation. Plus a "plan" strip ("If closed → next: Xerox counter, 40 m").
- Clarifying questions are shown as chips.
- Accessibility: TalkBack labels, large fonts, and a vibration pattern for turns. An audio-only guidance mode is optional (a future accessibility study).

### 6.6 Study mode
- Consent screen; participant ID.
- Condition switcher: Baseline / AR-only / Full, locked by the experimenter.
- Event log (all belief states, prompts, plans, user actions, timestamps).
- Optional ARCore session recording for replay.
- Export as a ZIP, copied to the laptop over USB like capture sessions.

---

## 7. Capture mode
This is the recorder of docs/08 §3. **First-run duty:** enumerate the ARCore `CameraConfig`s on the A56 (CPU image size, FPS, depth support), store them, and select the highest-resolution CPU image config that sustains 30 fps tracking. Fall back to the default 640×480. **Task P1.1 also measures** whether the optional higher-resolution CPU stream is available, and its cost.

---

## 8. Performance budgets

| Item | Budget | Notes |
|---|---|---|
| Phone render loop | ≥ 30 fps | ARCore + the app's OpenGL ES 3 renderer; heavy work off the GL thread |
| On-device OCR | ≤ 150 ms per call at ≤ 1 Hz | ML Kit v2 Latin; Kannada script not supported by ML Kit (server OCR handles mapping) |
| JPEG encode: routine VGA / high-res ≈1080p | ≤ 15 ms / ≤ 50 ms | Off the GL thread |
| Camera-texture readback (≈1080p, on demand) | ≤ 30 ms | Only for prompts, OCR and the low-texture fallback |
| Upload size per query | ≈ 40-60 KB routine (VGA, q = 85); ≤ 300 KB high-res | Routine queries dominate traffic |
| Server localization | p50 ≤ 150 ms, p95 ≤ 300 ms | §3.2 |
| End-to-end fix latency | p50 ≤ 400 ms | measured in P3 |
| Need query | p50 ≤ 2.5 s incl. LLM | batched scoring |
| Battery | ≤ 20% per 30 min continuous AR guidance | measured; ARCore + screen dominate |
| Client bundle | ≤ 25 MB | docs/08 §9 |

---

## 9. Error handling (summary)

| Failure | Detection | Behaviour |
|---|---|---|
| Server unreachable | timeout 2 s, 3 retries with backoff | Keep ARCore + last committed alignment. Show a "degraded" badge. Text/Wi-Fi/motion only. Name search offline |
| Weak or lost Wi-Fi | Android moves the default network to mobile data, or the Wi-Fi changes access point | Server sockets open on the Wi-Fi network whichever network is the default. A need or arrival check that fails on the network within 10 s is sent once more when Wi-Fi is back within 8 s. The offline note clears once `/healthz` shows the need service (D-0225) |
| Campus address out of reach | No Wi-Fi, or the campus connection does not open | With a known tunnel address, the request goes to the quick tunnel over the network Android chooses, and later requests stay there; the campus path is checked again every 15 s while on a Wi-Fi, and at each Wi-Fi change. Only a request whose campus connection never opened is sent again. The address comes from `/healthz` on the campus path or Developer settings (D-0227) |
| Wrong-floor fix | gates / weight dynamics | Hypothesis kept with low weight. Never committed without evidence (docs/07 §3.5) |
| ARCore tracking lost | `TrackingState` | Freeze AR content, show "move slowly", inflate Q, mark the next query `COLD` |
| Lift ride | motion detector | Reinit on served floors + one-tap floor question |
| LLM timeout | 8 s | Fall back to embedding retrieval + an uncalibrated top-5 list, clearly labelled |
| Empty conformal set | `|C| = 0` | Route to help desk; ask to rephrase |
| Verification unsure | `UNSURE` | Keep p; ask the user one tap: "Is it open?" |
| Bundle/map mismatch | HTTP 409 | Download the new bundle (diff if available) |
| Routine query replaced | HTTP 410 | Drop the old request; the newer query of the same device answers instead |
| Map version without calibrators | HTTP 503, `/healthz` DEGRADED | Treat as server unreachable; the operator fits the calibrators |

---

## 10. Testing strategy
- **Unit tests:** frames (golden transforms, both languages), the 4-DoF EKF (synthetic trajectories with injected drift, gate tests with tilted outliers), the GMF (scripted multi-floor scenarios), IG (toy maps with known optimum), line-graph A* (turn-cost optimality), common-prefix extraction, the conformal coverage simulator, DP versus brute-force enumeration for n ≤ 8.
- **Integration (CI on fixtures):** a synthetic two-floor mini-building with identical corridors and different room-number textures (rendered), golden queries, and an end-to-end server test (localize → expected hypotheses), plus need-service tests with a stub LLM.
- **Replay tests:** recorded ARCore sessions plus server logs → deterministic belief-trajectory regression tests.
- **Field tests:** the docs/09 protocol.
