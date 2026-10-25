# 10: Task Catalogue (Phases, Gates, Acceptance Criteria)

**Strategy: MVP first, research second.** The plan reaches a robust single-floor AR navigator (the MVP) early. The research contributions (multi-floor belief, active disambiguation, conformal needs, expected-cost search) are then layered onto a system that already works. Every phase ends in a **gate** with measurable acceptance criteria. Do not start the next phase's research features until the gate passes.

Steps 0 to 9 and 13 took 15 days (2026-10-11 to 2026-10-25); `STEPS.md` keeps the actual and the remaining days (D-0219).

---

## 0. How this catalogue is used

- `STEPS.md` (repository root) sets the **order of work** in sixteen steps (Step 0 to Step 15). Each step lists the task IDs below that it delivers.
- This file defines the **task IDs and their acceptance tests**. A task is done only when its acceptance test passes, automated wherever possible (`CLAUDE.md`, rule "Tests gate done").
- Working rules for Claude Code sessions (commit style, configs, pinning, logging) are in `CLAUDE.md`.

---

## 1. Phases

### P0: Environment and skeletons (1-2 weeks)
| Task | Acceptance |
|---|---|
| P0.1 Server platform: WSL2 + Ubuntu 24.04 on the workstation, Windows driver check, PyTorch (docs/11 §2.4-2.5; run `/setup-server`) | `torch.cuda.get_device_capability() == (12,0)`; a bf16 matmul benchmark runs; disk budget checked from Windows; versions recorded in `versions.md` |
| P0.2 Install pycolmap 4.x (incremental + global mapping in the wheel), hloc, LightGlue, PoseLib, MegaLoc, docTR in the `gpu` group (D-0083); build COLMAP from source with CUDA architecture 120 only if a GPU-accelerated step (e.g., MVS) is needed. Re-run the `feasibility-lab/` checks on the server GPU (`beliefnav_eval.vision_check`, E-05-02) | hloc demo (Sacre Coeur) reconstructs; LightGlue matches; P3P + gravity-gate test passes (`feasibility-lab/vision_blocks_check.py`) |
| P0.3 vLLM serving one 4-bit Qwen-VL-class 7-8B VLM for language and vision (D-0016), capped with `--gpu-memory-utilization` | `/v1/completions` returns token log-probs; an image chat request works; 40-prompt scoring latency and peak VRAM logged; text-only scoring compared with a same-size text LLM on the pre-registered need set (D-0016 check) |
| P0.4 Monorepo scaffold, CI (unit tests), the phone's network path to the server (D-0081), network test | CI green; the phone reaches the server `/healthz` over the chosen path; HTTP round trips from the PJ block have p50 ≤ 80 ms; laptop → server upload rate measured |
| P0.5 Android skeleton: ARCore session on the A56, pose HUD, **camera-config enumeration report** | App shows tracking state + pose; JSON report of CPU-image resolutions/FPS/depth support on the A56; **camera-texture readback at ≥ 1080p works** (async PBO). Plus the **mobile test suite T1-T10** of docs/17 §6: thermal soak, capture paths, OCR, clocks, connectivity map, second device, phone-down, transitions, Recording API, profiling. **Gate G1** (docs/16 §5) |

### P1: Capture app and first scan (≈2 weeks)
| Task | Acceptance |
|---|---|
| P1.1 Recorder per docs/08 §3 (images, poses, intrinsics, IMU, Wi-Fi, depth, annotations). **Clock check:** `SensorEvent.timestamp` uses `elapsedRealtimeNanos`, while ARCore's `Frame.getTimestamp()` base is undefined (likely `System.nanoTime()`). Log `(elapsedRealtimeNanos, nanoTime)` pairs, convert, and validate with gyro-vs-ARCore cross-correlation (docs/17 H1, T4) | 30-min recording without drops; timestamps monotonic; residual camera-IMU offset < 5 ms after conversion |
| P1.2 Session validator + HTML report | Report shows tracking loss, blur histogram, floor-label coverage |
| P1.3 Pilot scan: one floor, S1 + S2 | Two validated sessions; the protocol is updated from lessons learned |
| P1.4 **Decisive early experiment.** Scan two look-alike floors. Build per-floor maps with plain hloc (ALIKED+LG, MegaLoc). Localize queries from both floors against the *joint* map. Measure the **wrong-floor rate** with and without gravity-PnP and the doppelganger check. Also validate the server stack on InLoc against published numbers, and measure A56 ARCore drift per 100 m and across a lift ride | One table: wrong-floor rate and confident-but-wrong rate. This number motivates the whole paper; put it in the introduction. **Gate G2** (docs/16 §5): ≥ 10% → proceed as planned; 3-10% → broaden C1 to integrity in general; < 3% → add a second look-alike block/wing plus public multi-floor data, and shift weight to C2-C4 |

### P1b: Formative study (runs in parallel, ≈2 weeks of calendar time)
| Task | Acceptance |
|---|---|
| P1.5 Formative study per **docs/15**: online survey (N ≈ 60-100), observed wayfinding sessions with 8-12 newcomers (no app), 5-8 staff interviews, and a signage/look-alike audit of the building | Survey report; ≥ 300 need phrasings collected; design requirements derived and linked to FR/NFR IDs |

### P2: Mapping pipeline v1, one floor (≈3 weeks)
| Task | Acceptance |
|---|---|
| P2.1 Keyframe selection | ~1.5-3k keyframes per floor; blur filtering verified |
| P2.2 Global + local features; gated pair selection (docs/08 §4.3) | Pair statistics logged; no pairs violate the floor-label rule |
| P2.3 SfM (COLMAP 4.x global mapper) + Sim(3)/gravity alignment to ARCore | QA: registration ≥ 95%, median reprojection < 1.5 px, scale error < 1% vs tape |
| P2.4 Text anchors v1 | ≥ 90% of room plates on the floor detected as anchors (manual check) |
| P2.5 Nav graph v1 (walkable mask → skeleton → graph) + verifier tool v0 | Graph covers all corridors; operator fixes ≤ 10 edges |
| P2.6 Map store + client bundle + validator | Bundle ≤ 25 MB; hashes verified |

### P3: Localization server and offline evaluation harness (≈2-3 weeks)
| Task | Acceptance |
|---|---|
| P3.1 `/v1/localize`: retrieval → place clustering → LightGlue → gravity-checked PnP → covariance | p50 ≤ 150 ms server-side on the server GPU (RTX PRO 4500) |
| P3.2 Pseudo-GT for S2 (joint SfM S1+S2, with S2 excluded from the map) | GT uncertainty estimated (docs/09 §3.1) |
| P3.3 Offline evaluation harness (recall at thresholds, wrong-floor rate, latency) | Report generated from one command |
| P3.4 Model choice benchmark: MegaLoc vs SALAD vs BoQ; ALIKED vs SuperPoint; on S2 + a public benchmark subset (LaMAR or InLoc) | Choice documented in a decision record with numbers |
| P3.5 Fix-correctness calibrator `π(φ)` + covariance inflation | ECE reported; NEES ≈ 4 on held-out |
| P3.6 Network latency study (campus Wi-Fi on every mapped floor, D-0081) | p50/p95 RTT reported |

### P4: Android runtime MVP, one floor (≈3 weeks)
| Task | Acceptance |
|---|---|
| P4.1 Frame ring buffer, query scheduler, client with map-version pinning | Unit tests with a fake clock |
| P4.2 4-DoF EKF + gravity and Mahalanobis gates + rate-limited correction | Synthetic tests pass; on device, no visible jumps > 0.3 m/frame |
| P4.3 Line-graph A* + off-route detection + named-destination search | Unit tests (turn optimality); field test |
| P4.4 AR rendering (OpenGL ES 3): ribbon, arrows, labels, minimap | ≥ 30 fps on the A56 |
| P4.5 AR registration measurement tool (AprilTag checkpoints) | Median/p90 registration error at 5 tags reported |
| **MVP gate** | A visitor can be guided on one floor to named destinations; NFR-ACC-02 measured; demo video |

### P5: Multi-floor + aliasing-aware belief (≈3 weeks)
| Task | Acceptance |
|---|---|
| P5.1 Scan all floors + staircase bridges + lift lobbies (S1 + S2) | Validated sessions |
| P5.2 Multi-floor map with gating; cross-floor contamination QA = 0 | QA report |
| P5.3 GMF belief (spawn/merge/prune, `p_D` from localizability v0) | Scripted replay scenarios pass |
| P5.4 Text evidence (ML Kit on-device + anchors) | OCR read-rate vs distance curve measured |
| P5.5 Wi-Fi evidence (optional) + motion events (stairs, lift) | Floor-change detection precision/recall on recorded rides/climbs |
| P5.6 Integrity metrics and dashboard | Committed-wrong-floor rate on aliased start protocol |

### P6: Active disambiguation + robust guidance (≈2-3 weeks)
| Task | Acceptance |
|---|---|
| P6.1 View signatures + empirical localizability from S2 | `L(n,b)` map visualized; calibration of `L` checked |
| P6.2 IG action selection + prompt UI (visual + haptic) | Unit tests on toy maps; prompt latency < 100 ms |
| P6.3 Common-prefix guidance + uncertainty-adaptive cues | Replay tests; field pilot |
| P6.4 Pilot: passive vs random vs IG prompts (n = 3-4 people) | Time-to-correct-floor and failures reported (not in the current plan, D-0219) |

### P7: Affordance-annotated place graph + need service + verification (≈4 weeks)
| Task | Acceptance |
|---|---|
| P7.1 Detection + SAM 2 + 3D lifting + fusion; captions | ≥ 80% of verifier-confirmed POIs auto-proposed (recall) |
| P7.2 Verifier web tool v1 (objects, knowledge, timetables) | Floor verification ≤ 2 h |
| P7.3 Need service: expansion, retrieval, log-prob scoring, calibrator | Dev-set AUROC reported |
| P7.4 Conformal (Mondrian), clarification, availability, DP planner, explanations | Coverage within NFR-COV-01 on the dev split; DP = brute force for n ≤ 8 |
| P7.5 Verification service + app controller + Bayes update + replan | Verifier sensitivity/specificity measured on labelled frames |

### P8: Datasets and benchmarks (≈3 weeks, overlaps P6-P7)
| Task | Acceptance |
|---|---|
| P8.1 NeedQA collection (students write needs) + annotation (≥ 2 annotators) | ≥ 800 needs; Krippendorff's α reported |
| P8.2 BMSCE-MF localization dataset packaging (blurred), pseudo-GT, splits, loaders | Datasheet written; evaluation scripts run |
| P8.3 Baselines + ablations (docs/09) | Tables generated from logs |

### P9: User study (≈3 weeks; not in the current plan, D-0219)
| Task | Acceptance |
|---|---|
| P9.1 Ethics/consent package, approval from guide/department | Approval obtained |
| P9.2 Pilot (n = 3-4), fix issues | Protocol frozen |
| P9.3 Main study (n = 18-24, within-subjects) | Data complete; analysis notebook |

### P10: Paper and artifact release (≈4 weeks; not in the current plan, D-0219)
Paper(s) per docs/13. Code + dataset + models released with a license; reproducibility checklist.

---

## 2. Milestones

| Milestone | After phase | What you can show |
|---|---|---|
| **M1 MVP** | P4 | Single-floor robust AR navigation to named places, with measured registration error |
| **M2 Aliasing-aware** | P6 | Multi-floor belief, wrong-floor detection, active prompts. Enough for a workshop / IPIN-style paper |
| **M3 Need-aware** | P7 | Conformal need → plan → verify. Complete system |
| **M4 Hardened** | Step 14 (S14.1, S14.2) | A hardened, accessibility-reviewed system for the capstone demonstration (D-0219) |

---

## 3. Weekly rhythm (suggested)
- **Mon:** plan the week's task IDs. **Tue-Thu:** build with Claude Code, tests first. **Fri:** device/field test, replay logs, write the phase report.
- **One building visit per week** (scans or tests), with a checklist: charged phone, power bank, phone on campus Wi-Fi with mobile data off, app version, map version, consent forms (study weeks).
