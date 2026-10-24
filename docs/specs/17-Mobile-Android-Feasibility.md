# 17: Mobile Feasibility on Android (Samsung Galaxy A56): Harsh Review

**Question:** can BeliefNav's phone side really run on the team's Galaxy A56, all day, in a real building, with real users?
**Method:** verified device specifications; official ARCore/Android API documentation (quoted below); a workload budget; and a failure-mode review of every phone-side duty.

> ## Verdict
> **Feasible for the designed split.** The phone runs ARCore tracking, rendering, OCR, the belief filter and the UI, and the heavy ML runs on the edge server. Beyond ARCore's own cost (which every AR app pays), BeliefNav adds only a light load to the phone.
>
> **Not feasible with good UX on the A56:** running the *entire* pipeline on the phone, especially LLM-based need reasoning (§5).
>
> The review found **16 phone-side issues**:
> - **3 high-risk items** to test in weeks 1-2: thermal endurance, the camera/IMU clock base, and connectivity dead zones.
> - **5 engineering pitfalls with mandatory fixes**: image handling, high-resolution readback, the glance/phone-down UX, ARCore frame updates, and the mapping-capture load.
> - **8 lower risks**.
>
> Each fix is specified in the design docs (§7).

---

## 1. Device facts (verified)
| Item | Galaxy A56 5G | Source |
|---|---|---|
| SoC | Exynos 1580 (4 nm). CPU 1×2.9 GHz Cortex-A720 + 3×2.6 GHz A720 + 4×1.9 GHz A520 | GSMArena spec page |
| GPU | Xclipse 540 (AMD RDNA-based) | GSMArena |
| RAM | **6 / 8 / 12 GB variants** (check yours: Settings → About phone) | GSMArena |
| Battery | 5,000 mAh, 45 W charging | GSMArena |
| Sensors | Accelerometer, gyro, compass. **No barometer** | GSMArena; carrier spec sheets |
| Wi-Fi | 802.11ax (Wi-Fi 6), dual-band | GSMArena |
| OS | Android 15 at launch, 6 OS upgrades promised | GSMArena |
| ARCore | Supported, **Depth API supported** (depth-from-motion, no ToF sensor) | developers.google.com/ar/devices |

## 2. Official API facts that constrain the design (quoted)
| API | Fact (quoted) | Consequence |
|---|---|---|
| `Frame.acquireCameraImage()` | Returns `YUV_420_888`. Throws **`ResourceExhaustedException`** "if the caller app has exceeded maximum number of images that it can hold without releasing" | Images must be copied or encoded and **closed immediately**. A ring buffer of image objects is not allowed |
| `Frame.getTimestamp()` | "The time base of this value is specifically **not** defined, but it is likely similar to `System.nanoTime()`" | **Cannot** be compared directly with `SensorEvent.timestamp` (`elapsedRealtimeNanos`, which includes deep sleep). The two bases can differ by minutes to hours |
| `Camera.getImageIntrinsics()` / `getTextureIntrinsics()` | "unrotated camera intrinsics for the CPU image" / "… for the GPU texture" | High-resolution readback frames must use the **texture** intrinsics. Both are unrotated (sensor orientation) |
| `Camera.getPose()` / `getDisplayOrientedPose()` | Physical camera pose vs. "virtual camera pose … for rendering" | Use `getPose()` with images and PnP; use `getDisplayOrientedPose()` only for drawing |
| CPU image stream | "By default, the CPU image has a resolution of VGA (640x480)… an additional higher resolution image stream… may be expensive"; the GPU texture is "usually 1080p" | Two-tier capture (docs/06 §6.2) |
| Recording & Playback | MP4 datasets with custom data tracks. "ARCore APIs may produce different results during playback compared to recording." The recorded camera resolution is **not specified** | Log our own poses in a custom track; verify the recorded resolution on the A56 |
| Wi-Fi scanning | Foreground app: 4 scans / 2 min; developer toggle to disable throttling | Wi-Fi is a sparse, optional cue |
| Sensor rate | Rates above 200 Hz need `HIGH_SAMPLING_RATE_SENSORS` (Android 12+) | 100-200 Hz IMU is enough |

---

## 3. Phone-side workload budget (estimates, to be measured in test T10)
| Work | Rate | Cost (estimate) | Note |
|---|---|---|---|
| ARCore tracking + camera | 30 fps | The dominant, fixed cost of any ARCore app | Not ours to optimize |
| Rendering (ribbon, arrows, labels) in OpenGL ES 3 | 30 fps | Light GPU load | Simple geometry |
| ARCore Depth API (occlusion) | 30 fps | Noticeable CPU/GPU on depth-from-motion devices | **Off by default** (H9) |
| On-device OCR (ML Kit, VGA) | ≤ 1 Hz | ~50-150 ms per call | ≈ 5-15% of one core |
| Routine query encode (VGA JPEG) | ≤ 1 Hz | ~10-20 ms | Negligible |
| High-resolution capture (texture readback + JPEG) | On demand (a few per minute) | ~10-30 ms readback (async PBO) + ~40-80 ms encode | Off the GL thread |
| Belief filter, IG, prefix, routing | 10 Hz / on event | < 1 ms | Negligible |
| Network | ≤ 1 query/s | ~40-60 KB per routine query | ~0.5-3 MB/min |

**Conclusion:** BeliefNav adds roughly one small core's worth of work on top of a standard ARCore app. The real phone-side risks are **thermal, connectivity and ergonomics**, not compute.

---

## 4. Harsh findings

| ID | Finding | Severity | Mandatory fix / mitigation | Test (§6) |
|---|---|---|---|---|
| **H1** | **Clock bases differ.** ARCore frame timestamps are "likely `System.nanoTime()`" (`CLOCK_MONOTONIC`), but IMU `SensorEvent.timestamp` uses `elapsedRealtimeNanos` (`CLOCK_BOOTTIME`, includes sleep). Pairing them directly breaks stair/lift detection and IMU-ARCore consistency checks | **High** (silent bug) | Log both clocks together (`SystemClock.elapsedRealtimeNanos()` and `System.nanoTime()`) at session start and every 60 s, name the clock ARCore uses on the phone, and convert sensor timestamps into the ARCore base. Validate with gyro-vs-ARCore rotation-rate cross-correlation (residual < 5 ms). On the A56 ARCore uses the boot clock and the residual is 0.17 ms (E-04-03, D-0071) | T4 |
| **H2** | **Camera-image handling.** Only a few `Image`s may be held at once. `YUV_420_888` has row/pixel strides. Images are unrotated | Major | Acquire → copy or encode → `close()` within the same frame. The ring buffer keeps **only poses, intrinsics and timestamps** (3 s) plus ≤ 3 encoded JPEGs. Handle strides properly. Pass the rotation to ML Kit; keep PnP in the unrotated sensor frame | T2 |
| **H3** | **High-resolution readback.** The camera texture is `GL_TEXTURE_EXTERNAL_OES`. A naive `glReadPixels` stalls the GPU pipeline and drops frames, which degrades ARCore tracking | Major | Render the OES texture into an RGBA FBO (`samplerExternalOES` shader), read back **asynchronously with a PBO** (GLES 3.0) one frame later, encode the JPEG on a worker thread, and use `getTextureIntrinsics()`. Only on demand | T2 |
| **H4** | **Thermal endurance.** Continuous camera + ARCore + display + network on an Exynos mid-range SoC heats up over 15-30 min. Throttling lowers the frame rate, which degrades tracking | **High** (likely) | 30-min soak test. Monitor `PowerManager.getCurrentThermalStatus()` / `getThermalHeadroom()` and **adapt**: lower the OCR and query rates, then turn off Depth. Cap 30 fps; moderate brightness; dark UI; **no charging during use**; study blocks ≤ 25 min with cool-down | T1 |
| **H5** | **One phone = a single point of failure.** Back-to-back study sessions run into thermal and battery limits, and a drop or damage stops the study | **High** (operational) | Have **≥ 2 ARCore-supported phones** on study days (borrow teammates' phones). Calibrate per device: Wi-Fi RSSI offset, OCR legibility check, IG effort model. Ideally the backup is also an A56 | T6 |
| **H6** | **Connectivity dead zones** in lifts and stairwells, exactly where relocalization matters most | **High** | Queue the query and send it the moment connectivity returns. Local cues (text, motion) keep running. Survey Wi-Fi/5G coverage during the building audit (docs/15 Part 4). Place a dedicated router for study floors if needed. Relocalize immediately after exiting the lift or stairs | T5 |
| **H7** | **Ergonomics.** Holding the phone up for whole routes is unrealistic (arm fatigue, safety). If the phone is lowered or pocketed, ARCore tracking pauses | Major (UX) | **Glance mode:** world-locked AR only at decision points and on demand, with audio and haptic turn cues in between. Tolerate phone-down periods: ARCore usually keeps tracking if the camera sees the floor; when pocketed, inflate the belief and bridge ≤ 20-30 s with simple step + gyro dead reckoning (optional); relocalize on raise | T7 |
| **H8** | **ARCore updates its world model.** Internal map refinements and relocalization can shift past estimates; "ARCore occasionally updates its internal coordinate system" | Medium | Express the map alignment **relative to ARCore Anchors** created every ~10-20 m (local re-anchoring). Detect jumps (IMU vs. ARCore consistency) and inflate Q | T8 |
| **H9** | **Depth API cost and quality** on a depth-from-motion device | Medium | Occlusion is **off by default**, enabled only near decision points if thermal headroom allows. Never required for correctness | T1, T10 |
| **H10** | **Mapping-capture load.** 1080p JPEGs at 5 fps via readback is heavy for a 10-15 min scan | Medium | Prefer the **ARCore Recording API** (hardware video encoder) with a **custom data track carrying our own pose log**. Do not depend on playback reproducing poses. Verify the recorded resolution on the A56; fall back to readback at 2-3 fps if it is VGA | T9 |
| **H11** | **On-device ML acceleration on Exynos/Xclipse** (LiteRT GPU delegate, deprecated NNAPI, vendor NPU SDK access) is less proven than on Snapdragon/Tensor | Design constraint | Keep heavy ML on the **edge server** (the chosen design). A fully on-phone mode would mostly run on CPU (XNNPACK): feasible for localization at low rates; impractical for LLM need reasoning (§5) | n/a |
| **H12** | **6 GB RAM variant** | Low | Keep the app under ~1.5 GB; no on-device LLM. Fine for the server split | T10 |
| **H13** | **Permissions and OS** (CAMERA, FINE_LOCATION + location on for Wi-Fi scans, RECORD_AUDIO; One UI battery optimization) | Low | Clear permission flow; keep-screen-on in the foreground; disable power saving during scans and studies | n/a |
| **H14** | **Tracking failures** on blank walls, in low light and in lifts (`INSUFFICIENT_FEATURES` / `INSUFFICIENT_LIGHT`) | Medium (inherent) | Belief inflation + prompts + relocalization; map at two times of day; log the failure reasons as localizability labels | T8 |
| **H15** | **Wi-Fi RSSI bias across devices** | Low | Per-device offset calibration; soft cue only | T6 |
| **H16** | **Mobile data usage** | Low | ~0.5-3 MB/min; Wi-Fi preferred | T5 |

---

## 5. What does *not* run well on the A56 (and how we avoid it)
| Idea | Why not on the A56 | What we do instead |
|---|---|---|
| A 1-3B LLM on the phone for need reasoning | ~5-30 s per need query on CPU-class inference (estimate); RAM pressure on 6-8 GB variants | Server LLM. For offline mode, a **distilled small scorer** (< 1 s) |
| Full retrieval + LightGlue + dense fallback on the phone at our rates | CPU-bound on Exynos (uncertain GPU/NPU delegates). ~0.2-0.6 s per pair and heavy thermal load | Server pipeline. Offline mode uses prior-guided matching against 1-3 nearby keyframes at low rates |
| Continuous 1080p capture during navigation | Thermal and battery cost | VGA routine + on-demand high-resolution capture |
| Always-on Depth occlusion | Thermal cost | On demand only |
| Building the map on the phone | Building-scale SfM needs a GPU workstation | Server batch job |

---

## 6. Mobile feasibility test suite (weeks 1-2, part of gate G1)
| Test | Procedure | Pass criterion |
|---|---|---|
| **T1 Thermal soak** | 30 min of continuous guidance (ARCore + ribbon + OCR 1 Hz + queries) in a corridor. Log fps, `getThermalStatus()`, headroom and battery temperature | ≥ 28 fps median, no tracking-loss streaks > 2 s, thermal status ≤ MODERATE (else apply the adaptive policy and re-test) |
| **T2 Capture paths** | Enumerate camera configs. CPU image → JPEG timing. OES→FBO→PBO readback at ≥ 1080p; encode timing | Routine encode ≤ 20 ms. Readback ≤ 30 ms with no visible frame drop. Texture intrinsics logged |
| **T3 OCR** | ML Kit on VGA and readback frames of real door plates at 0.5-4 m | Read-rate vs. distance curve. High-resolution reads plates across a corridor |
| **T4 Clocks** | Log `elapsedRealtimeNanos` / `nanoTime` pairs and the ARCore timestamp. Cross-correlate gyro with ARCore rotation | Residual offset < 5 ms after conversion |
| **T5 Connectivity map** | Walk all floors, stairwells and lift lobbies, timing connections to the server over campus Wi-Fi (`tools/t5-logger.sh`) | p50 RTT ≤ 80 ms in corridors. Dead zones listed. Queued-query recovery ≤ 2 s after exit |
| **T6 Second device** | Repeat T1-T3 on the backup phone | Same pass criteria; per-device offsets recorded |
| **T7 Phone-down behaviour** | Lower the phone and pocket it for 10/20/30 s while walking, then raise it | Belief recovers (commit) ≤ 5 s after raise; no confident wrong arrows |
| **T8 Transitions** | Lift rides and stair climbs with logs | Events detected; ARCore jumps detected; relocalization after exit |
| **T9 Recording API** | Record 5 min with a custom pose track; inspect the MP4 resolution; replay | Resolution known; custom track intact; poses usable without playback |
| **T10 Profile** | Android Studio profiler (CPU, memory, GPU) during T1 | App memory < 1.5 GB; main thread jank < 1% frames |

Failing a test does not stop the project. It triggers the listed fallback (§4) and a re-test.

---

## 7. Where each fix is specified
- docs/06 §6.1: ring buffer stores **poses, intrinsics and timestamps only**, plus ≤ 3 encoded frames; images closed immediately (H2).
- docs/06 §6.2: two-tier capture via **OES→FBO→PBO async readback** with `getTextureIntrinsics()`; rotation handling (H2, H3).
- docs/06 §6.3: **clock conversion** between ARCore and sensor time bases (H1); **anchor-relative alignment** (H8).
- docs/06 §6.4: **glance mode**, audio/haptic cues, phone-down tolerance, Depth occlusion off by default, **thermal-adaptive policy** (H4, H7, H9).
- docs/08 §3: capture via the **Recording API + custom pose track**, with the clock rule (H1, H10).
- docs/04: requirements for glance mode, thermal adaptation and offline queueing (H4, H6, H7).
- docs/10 P0.5: the **T1-T10 test suite** as part of gate G1.
- docs/11 §3.2: a **second ARCore phone is required for study days** (H5).
- docs/12: risks R21-R23 (thermal, single device, dead zones).

## 8. Bottom line
The Galaxy A56 is **capable of BeliefNav's phone side**, because the design keeps the phone's job small. What can go wrong on mobile is mostly **heat, connectivity, ergonomics and timing details**, not raw compute. Each has a concrete fix and a week-1 test.

**Two things to accept:**
1. The full feature set needs the edge server.
2. A fully on-phone mode is possible only in reduced form: localization at low rates, plus a small distilled need scorer.
