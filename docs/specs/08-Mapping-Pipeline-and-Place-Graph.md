# 08: Mapping Pipeline, Affordance-Annotated Place Graph and Map Products

This is everything that runs **once per building** (plus incremental updates). It turns walking scans from the Samsung Galaxy A56 into: (1) a metric, gravity-aligned visual localization map, (2) scene-text anchors, (3) an open-vocabulary functional scene graph, (4) a navigation graph, (5) a localizability map and per-view signatures, and (6) the server and client bundles.

> **Design rule:** The phone only *records*. Every heavy step runs on the GPU server (RTX PRO 4500 Blackwell 32 GB). ARCore supplies metric scale, gravity and a good initial trajectory. Offline SfM supplies global consistency.

---

## 1. Design principles of the mapping pipeline
- **ARCore poses as the backbone.** The scan is recorded through ARCore, which gives metric, gravity-aligned, rolling-shutter-aware poses from per-device factory calibration. Offline SfM adds global consistency.
- **Same features offline and online.** The map is built from the learned features used at query time (ALIKED + LightGlue), so every map keypoint used for localization has a triangulated 3D point.
- **Look-alike floors are never merged.** Pair selection is gated by ARCore priors and operator floor labels. Continuous staircase sessions give the inter-floor transforms directly.
- **Semantics are extracted automatically, then verified.** Text anchors, the affordance-annotated place graph and the navigation graph are built automatically. A person checks them in about 1-2 hours per floor.

---

## 2. Scanning protocol (Galaxy A56)

**Device setup (once).** Install the capture app. Enable *Developer options → Wi-Fi scan throttling OFF* on the **scanning phone only**, so the mapping session logs dense Wi-Fi fingerprints. Users' phones keep throttling, and the online system is designed for that. Lock auto-rotation and set the brightness high.

**Before each session.** The phone is cool, unplugged and on the recording path (check the path setting: one bridge on 2026-10-15 was recorded on the JPEG path by mistake). Rest 15 to 20 min after any session over 15 min; if the phone overheats, split S1 into halves of about 15 min. Tape a start mark in each floor's main corridor.

**Sessions per floor** (two floors of a block take one long day for two people: one scans, one keeps the log sheet and the path clear):
1. **Mapping session S1.** Start and end on the floor's tape mark, so the closure error shows the drift. Walk every corridor in **both directions** at about 0.8 m/s, phone upright at chest height, camera facing forward with a slight downward tilt (~10°).
   - At every junction, room door and POI: stop and do a slow 360° turn (~6 s).
   - Enter public rooms (canteen, library, office counters, labs where permitted) and walk one loop.
   - Walk each lift lobby with a **"Lift door"** tap at every door and a POI note saying which floors that lift serves (for example "odd lift").
2. **Staircase bridges.** One continuous session per staircase per floor pair: start 15 m into floor k's corridor, tap Stairs start, climb, tap Stairs end, set floor k+1, and walk 15 m in. Do **not** stop tracking. Climb steadily and turn slowly at landings: a fast turn blurs every frame there and leaves a gap in the keyframes (E-06-02). Note the start heading and time on the log sheet, so each bridge can be matched to its staircase; walk back down without recording. A locked staircase gets its link from the S1 Stairs start taps and the posted plan (D-0101).
3. **Lift lobby sessions** only where one lift serves two mapped floors: scan the lobby on each of those floors with Lift door taps; do not scan inside the car. Where no lift joins the mapped floors, the S1 lobby walks are enough.
4. **Second session S2** at a different time of day, ideally a different day: the same route, faster, with less care. It is used **only** for held-out localization evaluation and the localizability estimates (§8). It is never put into the map. Check its coverage against S1 on site; the S2 sessions of a floor together should pass within about 4 m of the whole S1 track.
5. **Floor labels.** Tap the current floor number in the first seconds of each session (a late tap leaves the start unlabelled) and after every stair climb. These labels become a hard constraint for pair gating (§4.3).
6. **Validate on site.** Run the session validator (S7.0) on the first S1 before the other scans; any FAIL stops the scanning until its cause is fixed.
7. **For the scale check (§4.6).** Two tape-measured spans per floor between features visible in the map, such as door-frame edges, and photos of the posted floor plans.

**Corrections after the scan.** A wrong tap or session kind is corrected on a copy: the original file is kept beside it (`annotations.original.jsonl`, `session.original.json`) and `corrections.json` records each change and its reason.

**Operator annotations during the scan (one tap each):** floor number, "Lift door", "Stairs start/end", "Entrance", "POI here" (optionally with a voice note such as "canteen counter"). Each is stored with its timestamp and ARCore pose. This cuts later annotation work sharply.

**Verification frames (D-0202).** The same Capture mode has a "Verification frames" panel: the operator picks a place of the installed map and a question (open, there, working, free seat), points the camera at the place and taps the true answer. Each tap is a `VERIFY` annotation with `place`, `question` and `answer`, and keeps that frame's image; the frames measure the arrival verifier's sensitivity and specificity (docs/07 §9, S12.5). The mapping stages ignore these taps.

**Lighting and people.** Scan in normal operating lighting. Crowds are acceptable, because learned features and RANSAC are robust to them. Blur faces before any dataset release (§11).

---

## 3. Capture app logging specification

The capture mode of the Android app records, per session:

| Stream | Rate | Format | Notes |
|---|---|---|---|
| CPU camera image | 5 fps (every 6th frame at 30 fps) **plus** every frame the operator marks | JPEG q=90 at the highest CPU-image resolution the A56 offers in an ARCore `CameraConfig`; enumerate configs on first launch, default ARCore CPU image is 640×480 | Named by ARCore timestamp (ns) |
| Camera pose `T_{A←C_gl}` | every frame (30 Hz) | JSON lines, `frames.jsonl` (`CaptureFrame`, D-0069) | `Camera.getPose()`, tracking state, failure reason |
| Intrinsics | every frame | fx, fy, cx, cy, width, height, in each `CaptureFrame` | `Camera.getImageIntrinsics()` and `getTextureIntrinsics()` |
| Depth (ARCore Depth API) | 5 fps | 16-bit PNG + confidence | Used for object lifting (§6). Files are named by the frame that read them; the depth image's own time is `depth_t_ns` in that `CaptureFrame`, because ARCore depth can be older than the frame, and depth pairs with the pose of `depth_t_ns` |
| IMU | 200 Hz | accel, gyro, magnetometer (SensorManager), CSV `imu.csv` | `SensorEvent.timestamp` uses `elapsedRealtimeNanos`; ARCore `Frame.getTimestamp()` has an undefined base, the boot clock on the A56 (T4, D-0071). **Log `(elapsedRealtimeNanos, nanoTime)` pairs** at start and every 60 s (`clock.jsonl`), and convert (docs/17 H1). The A56 delivers 250 Hz for accelerometer and gyroscope and 125 Hz for the magnetometer when asked for 200 Hz |
| Wi-Fi scans | as fast as the OS allows (throttle disabled) | BSSID, SSID hash, RSSI, frequency, timestamp | Fingerprints for §3.4(b) in docs/07 |
| Operator annotations | events | JSON lines | floor, lift, stairs, POI, voice-note file |
| Session metadata | once | JSON, `session.json` (`CaptureSession`) | device model, ARCore version, camera config, app version |
| Summary | once, at the end | JSON, `summary.json` (`CaptureSummary`) | frame drops, monotonic timestamps, tracking losses, measured IMU rates, counts |

The file formats are the `capture` contracts (`schemas/capture/v1/`, with the folder layout in `beliefnav_core/schemas/capture.py`). The output is a session folder (`session_<ts>/`) that is copied to the laptop over USB and then to the server: Chrome Remote Desktop's file upload for now (D-0094); on campus the network carries about 9 MB/s from the laptop to the server (E-05-09). Raw sessions are archived on the laptop-side HDD (docs/11 §2.6). A **session validator** checks for frame drops, monotonic timestamps, tracking-loss segments, image blur (Laplacian variance), and floor-label coverage, and produces an HTML report.

**Preferred capture path for mapping: the ARCore Recording API.** It writes MP4 using the hardware video encoder, which is much lighter than encoding JPEGs. Add a **custom data track carrying our own per-frame pose, intrinsics and tracking-state log**. Do not rely on playback to reproduce poses: ARCore warns that "APIs may produce different results during playback". The recorded video resolution is not documented, so verify it on the A56 (test T9, docs/17).
- If the recording is only VGA, use on-demand texture readback at 2-3 fps for mapping keyframes instead.
- Recordings are also the main tool for **repeatable debugging** of the online pipeline without walking the building again.

---

## 4. Visual map reconstruction (SfM with ARCore priors)

### 4.1 Keyframe selection
From each session, keep a frame if the camera moved ≥ 0.30 m or rotated ≥ 10° since the last kept frame, its blur score is above the 20th percentile of the session, and ARCore tracking was `TRACKING`. Expected count: about 1,500-3,000 keyframes per floor.

On the recording path every tracked video frame is a candidate. A video frame gets its pose from the custom-track sample with the same container time (pts); the pts do not advance in step with `t_ns`, so no fixed time offset is used. The kept frames are written as JPEG files into the keyframe stage folder.

### 4.2 Features
- **Global descriptor:** **MegaLoc** (DINOv2-B + SALAD head, 8,448-D, **MIT licence**; best published indoor numbers, e.g., Baidu Mall R@1 87.7) on every keyframe. It is used for retrieval pairs, loop closures and online retrieval. Ablations: BoQ-DINOv2, AnyLoc, EigenPlaces (docs/09 §3.2). Note: SALAD's own code is GPL-3.0, so do not ship it inside the deployable stack.
- **Local features:** **ALIKED** (BSD-3, ≤ 2,048 keypoints, images uprighted with ARCore gravity because ALIKED has limited rotation invariance) + **LightGlue** (Apache-2.0). SuperPoint + LightGlue is a baseline only, because SuperPoint/SuperGlue pretrained weights are non-commercial.
- **Licence rule:** the deployable app and server use only permissive components (ALIKED, LightGlue, MegaLoc, RoMa v2 (MIT), COLMAP 4.x (BSD)). Non-commercial models (MASt3R, Reloc3r, Doppelgangers++, ACE, SuperPoint) are used only for offline research, baselines and ground truth. Full licence table: `research-papers/01-visual-localization-core/FINDINGS.md` §1.

### 4.3 Pair selection (prevents doppelganger merges)
Candidate pairs (i, j) are the union of:
1. **Sequential:** within ±8 keyframes in the same session.
2. **Prior-spatial:** same session or bridged sessions, ARCore camera centres within 6 m, viewing directions within 60°, and |Δy| < 1.5 m.
3. **Retrieval:** top-15 by global descriptor, **kept only if** both frames have the same operator floor label, neither frame is on a stair climb (a bridge's frames between Stairs start and Stairs end), **and**, within one ARCore frame, the prior distance is under 30 m.

4. **Cross-frame retrieval:** each keyframe's top-10 among the keyframes of other ARCore frames (other sessions, or other segments of its own session after a tracking loss) that rule 3's gate allows. A plain top-15 is filled by a session's own neighbours, and frames are joined only through pairs across them.

Rule 3 is the crucial guard: two visually identical corridors on floors 2 and 3 can never be matched with each other, so SfM cannot fuse the floors. Staircases look alike too, so a climb matches nothing outside its own bridge, and two bridges (different staircases) are never matched with each other (D-0120).

**Cross-session alignment (S1 of different floors and bridges).**
- A bridge's floor k end matches floor k and its floor k+1 end matches floor k+1, so floors are connected through the bridge sessions.
- Each bridge's own ARCore trajectory is continuous, and it constrains the floor-to-floor transform, including floor height.
- Frames are joined by 4-DoF links (a turn about +y and a shift) fitted to 3D-3D matches, along a maximum spanning tree of the links. A link between two sessions must put the smaller frame's Wi-Fi scans within 8 m (median) of where the larger frame heard similar Wi-Fi on the same floor. Segments of one session (split at tracking losses) are separate frames joined the same way, because ARCore can come back from a loss in a turned frame (D-0122). In a building whose floors share one layout, each upper floor is first placed by overlaying its walked corridors on the reference floor's, the candidate chosen by the stair bridges whose first scans then land where the reference floor's Wi-Fi heard them (D-0124). Links are added strongest first; a link that would close a cycle is kept only if it agrees with the frames already joined within 2 degrees and 0.5 m, and is otherwise rejected (D-0123).

### 4.4 Reconstruction
- **Matching:** LightGlue on the ALIKED features of the selected pairs (§4.3), then the VIO-consistency gate below; COLMAP verifies the surviving pairs geometrically.
- **Mapping:** COLMAP 4.x incremental mapper (or the GLOMAP-based global mapper for speed), allowed to return **several models** instead of forcing merges. Models are kept apart and joined only through verified staircase-bridge sessions.
- **Priors (D-0098):** each session has its own ARCore frame, so priors are applied after alignment. Each model is aligned to every session's ARCore trajectory by a robust Sim(3) (RANSAC + Umeyama on camera centres; for a nearly straight walk the rotation comes from the camera orientations), moved into the ARCore frame of its largest session, and then bundle-adjusted with every session's ARCore centres, carried into that frame, as Cartesian position priors. Prior sigma = 0.05 m + 1.5% of the path walked since the session start (retuned from measured A56 drift in S6.4). This fixes metric scale and gravity and removes scale drift along long corridors.
- **Video without poses (D-0098):** a plain phone video is mapped through the same stages with keyframes chosen by sharpness, an unknown camera refined by the bundle adjustment, and no alignment; the model has no metric scale or gravity and serves only to test matching and mapping on real images.
- **Loop-closure hygiene:**
  1. Run a **doppelganger classifier** (Doppelgangers, ICCV 2023, MIT) on every *cross-session* pair and drop pairs below a calibrated threshold. Report its precision/recall on our labelled cross-floor pairs: its indoor generalization is unproven, which makes this a publishable side result.
  2. Gate same-session loop closures (prior and retrieval pairs) by **VIO consistency**: the matched relative pose must agree with the ARCore relative pose within 3 sigma, with rotation sigma 1 degree + 0.1 degree per metre walked between the frames, and direction sigma 10 degrees above a 0.5 m baseline.
- **Single-session floor maps (D-0107):** a floor walked in one session is mapped from its ARCore poses: COLMAP triangulates the points with the poses fixed, the prior bundle adjustment then lets the poses move within the prior sigma, and one more triangulation lets tracks split by drift merge. The incremental mapper folds look-alike junctions and corridors of the PJ floors (E-06-03, E-06-04), so it is kept for multi-session models, where ARCore frames differ.
- **Fallback if SfM fragments:** the same triangulation from fixed ARCore poses, per session, then bundle adjustment with prior terms. For low-texture segments, try GlueMap or line maps (LIMAP).

### 4.5 Gravity alignment and frame definition
- After alignment, rotate so ARCore gravity becomes −y.
- Set the origin at a named anchor place of the building, on the floor, and set yaw so a main corridor runs along +x. The anchor is recorded in the manifest as `frame_anchor`. For the PJ block it is the floor 5 lift lobby by the Ganesha idol, with +x along the middle corridor towards the other lobby (D-0117).
- **Check:** the mean tilt of the per-session Sim(3) alignments to the reference session is below 1 degree, and so is the median angle between the map's +y and ARCore's up seen from each registered camera.
- A model without a recorded anchor (public data, test videos) keeps the ARCore frame of its largest session (D-0098).

### 4.6 Map QA (automatic report)
- Registration rate per session (target ≥ 95%).
- Reprojection error (median < 1.5 px).
- Mean track length.
- Per-floor height consistency: all floor-k keyframes within ±0.5 m of the floor's median camera height.
- **Cross-floor contamination check:** no 3D point is observed by keyframes with different floor labels unless they are bridge keyframes.
- Scale check against two tape-measured distances per floor (< 1% error). Without tape spans, scale is checked for consistency against known building distances and between floors of the same layout, and the report says the absolute check is open (D-0113).
- Optional: Doppelganger-classifier verification on retrieval pairs as a second line of defence (see research-papers/01/FINDINGS.md).

---

## 5. Scene-text anchors

1. Run OCR on every 2nd keyframe at full resolution with **docTR** (Apache-2.0, pure PyTorch; verified in `feasibility-lab/` to read an oblique, blurred "ISE-304" plate), or PaddleOCR PP-OCRv5 (CPU is fine for this offline step). Keep detections with confidence ≥ 0.85 and box height ≥ 12 px.
2. **Normalize:** uppercase, unify O/0 and I/1 in alphanumeric codes, strip spaces and hyphens in room codes ("ISE - 204" → "ISE204"), and keep a raw copy.
3. **Lift to 3D:** use the median of the SfM 3D points whose observations fall inside the box. If there are fewer than 5, triangulate box centres across views of the same normalized string within 3 m (DLT + robust refinement).
4. **Cluster** by string and 3D proximity (DBSCAN, eps = 1.0 m) into anchors `{id, text_raw, text_norm, floor, xyz, normal, n_obs, legibility_m, ocr_conf}`.
   - `normal` is the mean of the inward viewing directions.
   - `legibility_m` is the 90th-percentile distance at which the string was read.
5. **Classify** each string as a **room code**, a **name/label** ("HOD Office", "Canteen") or **generic** ("EXIT", "PUSH", "FIRE EXTINGUISHER"). Generic strings are kept, and their low information content is handled automatically by the evidence model (docs/07 §3.4a).

---

## 6. Affordance-annotated place graph (open-vocabulary scene graph)

> **Terminology:** we call this an *affordance-annotated place graph*, not a "functional 3D scene graph". In the literature (OpenFunGraph, FunGraph) that term means interactive object parts and functional edges for robots. Ours annotates places and objects with *need-level affordances* ("can print", "quiet seating with sockets"), text anchors and time-dependent availability (docs/03 §5).

**Minimum viable place graph (no dependency on automation).** The navigation-critical layer is built from reliable sources:
- **rooms** from door-plate text anchors (§5);
- **POIs** from operator taps during the scan (§2);
- **knowledge** (hours, services, timetables) entered in the verifier.

The automatic open-vocabulary pipeline below **adds** objects and captions (water dispensers, sockets, printers, benches) and proposes affordances. If it underperforms, the system still works with the minimum viable graph plus manual additions in the verifier.

**Hierarchy** (HOV-SG-style): `Building → Floor → Area (corridor segment / hall / room) → Object/POI`. Node schema in docs/06 §2.

**Pipeline** (all on the server; frames sub-sampled to about one per 0.5 m):
1. **Detection.** An open-vocabulary detector runs on each frame with a building vocabulary: about 120 generic indoor classes plus campus-specific ones such as printer, xerox counter, water dispenser, water cooler, power socket, charging point, vending machine, notice board, first-aid box, wheelchair ramp, lift door, staircase, restroom sign, drinking-water tap, bench, sofa, study table, canteen counter, ATM, CCTV, fire extinguisher, dustbin. Use **permissively licensed** detectors: OWLv2 (Hugging Face Transformers, Apache-2.0) or Florence-2 (MIT). Ultralytics YOLOE/YOLO-World are AGPL-3.0, so they are for offline research only and stay out of the deployable stack. Prefer models with no custom CUDA ops, for Blackwell compatibility.
2. **Masks.** SAM 2 (box-prompted) produces instance masks.
3. **3D lifting.** Back-project mask pixels using depth: (a) ARCore depth maps where confidence is high, else (b) monocular metric depth (Depth-Anything-V2-metric / MoGe-class), scaled per frame by a least-squares fit to that frame's SfM points. Downsample with a voxel grid (2 cm).
4. **Fusion across views** (ConceptGraphs-style): associate detections to existing nodes by 3D overlap and embedding similarity (SigLIP-2/CLIP crops). Merge the point sets, keep a running mean of embeddings, and store the class histogram and the best-view crop (largest, sharpest, most frontal).
5. **Captions.** A local VLM (Qwen2.5-VL / Qwen3-VL class, 7-8B) writes one-sentence captions per object (best crop) and per room/area (3-5 views). Example: "a self-service printer next to a coin box".
6. **Areas and rooms.** Segment each floor's walkable mask (§7) into corridor segments at junctions. Door detections plus text anchors define room nodes ("ISE-204 · Seminar Hall"). An object is attached to the area or room whose region contains it.
7. **Affordances.** An LLM maps each object/room label + caption to a short affordance list (e.g., "water cooler" → {drink water, refill bottle}). These are **suggestions** for the verifier UI and retrieval keys; ground truth comes from the human verification step.
8. **Human verification (≈1-2 h per floor).** In the web tool, accept/reject/edit auto-proposed POIs and functional objects, merge duplicates, add names, and attach **knowledge**:
   - opening hours, services ("prints A4 colour, ₹2/page"), access restrictions;
   - **class timetables per room**, imported as CSV, so the system knows whether a classroom is free (quiet) right now.

The scene graph is a JSON graph (docs/06 §2.3) plus an embedding matrix for retrieval.

---

## 7. Navigation graph extraction

For each floor:
1. **Walkable mask.** A 0.10 m occupancy grid. Cells are walkable if they lie under an S1/S2 camera trajectory (dilated by 0.45 m), or if they are confident floor points from SfM/depth near the floor's ground height and connected to trajectory cells.
2. **Skeleton.** Morphological cleaning, then medial axis (`skimage`), then graph (`sknw`), then simplification (Douglas-Peucker, 0.3 m). Nodes are junctions, ends, and samples every ≤ 5 m.
3. **Attachments.** POI/room/door nodes connect to the nearest skeleton point with a straight edge if it is collision-free in the mask. Lift and stair nodes come from operator annotations.
4. **Inter-floor edges.** Stairs: edges between the stairs-start and stairs-end nodes of the bridge session, with `accessible = false`. Lift: lift-door nodes on different floors within `lift_stack_radius_m` (4 m) horizontally form one shaft, and a clique joins its doors on floors a multiple of `lift_floor_step` apart (1, or 2 where one lift serves the odd floors and its neighbour the even ones, as in the PJ block, D-0101 and D-0198), with `accessible = true`, `L_mean = 0` and cost = wait (30 s) + travel (5 s/floor) converted to metres at 1.2 m/s.
5. **Edge attributes:** length, `accessible`, corridor width (distance-transform minimum), mean localizability `L̄` (§8), floor change.
6. **Verification:** the same web tool shows the graph over the point cloud. The operator fixes mistakes (blocked doors, one-way gates).

---

## 8. Localizability map and view signatures

For every nav-graph sample node n (every ~2 m along edges) and 8 heading bins b:
1. **Nearest view:** the mapping keyframe(s) within 1.5 m and ±30° of (n, b).
2. **Signature `σ(n,b)`:** its global descriptor (stored PCA-reduced to 128-d float16 on the server and 64-d int8 in the client bundle), the IDs of text anchors legible from (n, b), and the number of well-observed 3D points in view (track length ≥ 3).
3. **Empirical localizability `L(n,b)`:**
   - Relocalize every S2 frame through the *full online server pipeline* against the S1-based map.
   - Mark success as error < 0.5 m / 5° and correct floor, against pseudo-GT from a joint SfM of S1 + S2 (docs/09 §3.1).
   - Bin by (n, b) and set `L = (successes + 1)/(trials + 2)`.
   - Bins with no trials get a logistic model on [#3D points in view, aliasing score, #legible anchors], fitted on the binned data.
4. **Aliasing score:** the maximum cosine similarity between `g(n,b)` and any signature at a place > 10 m away **or** on another floor. A high value marks a place where wrong-floor fixes are likely. It drives the gates in docs/07 and is a reported dataset statistic.

These maps feed the active disambiguation (docs/07 §4), the detection probability `p_D` (docs/07 §3.3), and reliability-aware routing (docs/07 §7.2).

---

## 9. Map products and bundles

**Server map store**: `maps/<building_id>/<version>/`:
```
manifest.json            # version, hashes, model ids, created_at, frame convention
sfm/                     # COLMAP model (cameras.bin, images.bin, points3D.bin), metric, gravity-aligned M
features/local.h5        # per-keyframe keypoints + descriptors (ALIKED), point3D ids
features/global.npy      # [K × D] global descriptors (fp16) + keyframe_ids.json
keyframes.jsonl          # id, session, floor, T_M_cam, intrinsics, sharpness, timestamp (D-0118)
text_anchors.json
scene_graph.json + scene_embeddings.npy
nav_graph.json
localizability.jsonl     # (node, bin) → L, alias score, text ids, kf ids (D-0118)
wifi_fingerprints.json
calibration/*.json       # all fitted calibrators of docs/07 §9 (versioned with the map)
```

**Client bundle**: `<building_id>_<version>.bnav` (zip, typically < 20 MB):
```
manifest.json
nav_graph.json
floors/<f>.png + floors/<f>.json   # minimap raster + pixel↔M transform
text_anchors.json                  # strings, xyz, normal, legibility, floor
view_signatures.json               # per (node, bin): 64-d int8 desc, L, alias, text ids
scene_graph.json                   # public places: floors, rooms, POIs
poi_public.json                    # names/categories for offline name search
wifi_fingerprints.json             # optional: strongest access points per place
calibration_client.json            # OCR/Wi-Fi/motion likelihood parameters
```
Every file is JSON (the phone's `BundleLoader` reads them as is) except the minimap PNGs; `manifest.json` lists each file with its SHA-256.

**Versioning.** Every bundle is content-hashed, and the map version `<building_id>_<label>-<8 hex>` is named from the content (D-0118); `maps/<building_id>/current` names the served version, and the API serves bundles by `building_id` (`docs/06 §2.6a`). The server rejects relocalization requests whose `map_version` does not match, so the phone and server can never silently use different maps.

---

## 10. Compute and time estimates (RTX PRO 4500 Blackwell 32 GB, 12-core Xeon, 48 GB RAM for WSL2)

Assumed scale: a 5-floor block, ~12,000 keyframes. Each stage is a resumable CLI step with cached outputs. The figures are estimates, measured in Phase P2: the GPU stages may finish sooner than listed, and the CPU-bound bundle adjustment later, on 12 cores (D-0080). Online services are stopped during mapping, except vLLM for the caption stage (docs/11 §2.3).

| Stage | Estimate |
|---|---|
| Keyframe selection + validation | minutes |
| Global descriptors (12k frames) | ~8-15 min |
| Local features ALIKED-2048 | ~15-20 min |
| LightGlue matching (~30 pairs/frame ≈ 360k pairs, batched) | ~1.5-3 h |
| COLMAP 4.x reconstruction (global mapper; incremental as fallback) | ~1-6 h (global mapper faster; bundle adjustment is CPU-bound) |
| OCR + text anchors | ~30-40 min |
| Scene graph (detection + SAM 2 + lifting + fusion on ~4k frames) | ~1.5-4 h |
| VLM captions (~2k nodes) | ~45-90 min |
| Nav graph + localizability (S2 relocalization of ~6k frames) | ~1-1.5 h |
| **Total (unattended)** | **≈ one day per building version (overnight runs)** |

---

## 11. Privacy and ethics in mapping

- Scanning happens in public/common areas with the college's permission. Notices are posted on scanning days.
- Before anything is stored in a released dataset, faces and screens are blurred with an automatic face detector plus manual spot checks.
- Raw scans stay on the lab server.
- The released dataset (docs/09 §6) includes only blurred images, poses, features and annotations.
