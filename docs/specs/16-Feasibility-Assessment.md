# 16: Feasibility Assessment

**Subject:** BeliefNav, as specified in docs/04-09 and docs/15.
**Review date:** 2026-10-02.
**Method:** an adversarial component-by-component review against the platform facts verified in `research-papers/*/FINDINGS.md`, the hardware the team has (Galaxy A56, a GPU workstation with at least 24 GB VRAM; the confirmed machine is in docs/11 §2.1), and realistic team effort with Claude Code.

> ## Verdict: **FEASIBLE**
> - Every component uses proven, open-source methods running on the team's actual hardware. The research contributions are algorithms on top of these components and need little extra compute.
> - The review found **no show-stopper**. It found **9 issues**, and each one is resolved in the design (§4).
> - The project depends on **4 go/no-go gates** in the first weeks (§5) and **3 external dependencies** that must be secured early: GPU workstation access, building/ethics approvals, and data-release permission.

---

## 0. Executed verification (evidence, not just analysis)
Every component that can run without the phone or the GPU server was **actually executed** on the dev laptop (CPU), and every dependency was checked live in its package registry. Full results: `feasibility-lab/EVIDENCE.md`.

| Check | Result |
|---|---|
| Dependencies (PyPI, GitHub, Google Maven, Maven Central) | All exist and are current. Resulting choices: the COLMAP 4.x global mapper (GLOMAP lives inside COLMAP); OWLv2/Florence-2 as detectors (Ultralytics is AGPL); P3P + gravity gate (PoseLib has no Python upright solver) |
| Core algorithms C1-C4 (8 tests) | **8/8 pass**: EKF error 0.11 m with 100% outlier rejection; wrong-floor commits **0.29%** (vs 50.5% for "trust the best fix"); exact DP = brute force; conformal coverage on target with the PAC quantile; certified loop holds on fresh data |
| SfM (pycolmap 4.2.1) | Incremental + global mapping: 40/40 images, ~0 error |
| Matching (ALIKED + LightGlue, real photos) | 881 geometric inliers |
| PnP (PoseLib, 40% outliers) | 0.006° / 0.4 mm, 14 ms |
| Retrieval (MegaLoc, real photos) | Same place 0.80 vs different place 0.04 |
| OCR (docTR, oblique blurred plate) | Read "ISE-304" exactly |
| Need scoring (pre-registered, 24 pairs) | AUROC 0.84 (0.5B model) → **1.00 (1.5B model)** |
| Issues found by running code | 4 algorithm refinements (OCR digit confusion + certified commit threshold, PAC conformal, LTT margin, honest effect size), specified in docs/07 |

**Only two things remain unverified, and nothing can verify them before the hardware is in hand:**
1. Behaviour on the Galaxy A56 (test suite T1-T10, docs/17).
2. GPU-server performance and real-world accuracy (gates G1-G2, docs/09).

---

## 1. Ratings by dimension

| Dimension | Rating | Why | Main risk |
|---|---|---|---|
| **Technical** | Feasible (high confidence) | Every module has a working open-source basis (ARCore, hloc/LightGlue/MegaLoc/COLMAP, PoseLib, vLLM, ML Kit). The novel parts are lightweight algorithms (filters, information gain, prefix search, conformal calibration, DP) | Map quality in long plain corridors; A56 camera-stream limits (§3, §4) |
| **Economic** | Feasible | About ₹25-70k total if the GPU is arranged: subscription, evaluation kit, participants (docs/11) | Having to buy or rent a GPU if access falls through |
| **Schedule** | Feasible, tight for the earliest venue | MVP in about 2-2.5 months; submission-ready in about 8 months part-time (docs/10) | IMWUT May 1 2027 is tight; Aug 1 2027 is comfortable |
| **Operational / data** | Feasible | Needs about 200-250 person-hours of field and data work (§6) plus building access | Recruiting unfamiliar participants; total-station availability |
| **Legal / ethical** | Feasible with approvals | Consent, minimal data, no image retention, permissive licences | Public release of building imagery needs written permission |
| **Research / publication** | Feasible; strength depends on the evidence | Five separable contributions (docs/03) with defined experiments (docs/09) | The C1 story depends on how often look-alike floors actually fool the baseline in BMSCE (gate G2) |

---

## 2. What has to be true (and is)
| Requirement | Status | Evidence |
|---|---|---|
| The phone supports ARCore with depth | | Galaxy A56 is listed with Depth API support (developers.google.com/ar/devices) |
| No barometer needed | by design | Floor cues: text, Wi-Fi, motion events, prompts (docs/07 §3.4) |
| A GPU that fits all online models | | RTX PRO 4500 Blackwell 32 GB with one shared VLM (D-0016); estimated online footprint 12-21 GB (docs/11 §2.3) |
| Server software platform | with care | Blackwell (sm_120) needs CUDA 12.8 or newer builds, which current PyTorch and vLLM releases provide; Linux stack in WSL2 on Windows 11 (D-0080, docs/11 §2.4-2.5) |
| Server latency ≤ ~150 ms per fix | | LightGlue 7-15 ms/pair on desktop GPUs; retrieval < 10 ms (research-papers/01 FINDINGS §2.2) |
| Local LLM with log-probs, in seconds | | vLLM + 7-8B 4-bit VLM; ~40 short yes/no prompts with a shared prefix fit within ~1-2 s (to be measured in P0.3) |
| No paid APIs / cloud | | All models are local and open-weight |
| Building can be scanned and studied | (user confirmed) | Approvals still to be formalized (G4) |

---

## 3. Technical feasibility, component by component

| Component | Approach | Why it works | Residual risk | Mitigation | Rating |
|---|---|---|---|---|---|
| Capture app | ARCore session + logger (poses, intrinsics, CPU images, IMU, Wi-Fi, depth, operator taps) | Standard ARCore and Android APIs | A56 may offer only VGA CPU images | Record 1080p via the ARCore Recording API (MP4 + custom pose track), or read back the camera texture (§4 RF-1) | |
| SfM mapping | ALIKED + LightGlue + COLMAP 4.x pose-prior / global mapper, floor-label pair gating | hloc pipelines are mature; COLMAP 4.x has pose priors and a multi-component mapper | Fragmentation in plain corridors | Dense coverage with 360° turns, fixed-pose triangulation fallback, extra passes, line features | (medium effort) |
| Text anchors | docTR (verified) or PaddleOCR on mapping frames + 3D triangulation | Plates are read up close during the scan protocol | Small plates | Operator stops at doors; measured character heights | |
| Place graph | Room/POI nodes from plates + operator taps + verifier; automatic object detection on top | Human verification guarantees correctness | Automatic small-object detection quality | **Minimum viable place graph** does not depend on automation (§4 RF-3) | |
| Nav graph | Walkable mask → skeleton → graph, verified | Standard image processing | Odd geometries | Manual edits in the verifier | |
| Localization server | MegaLoc → place clustering → LightGlue → gravity-checked PnP → calibrated hypotheses | Current best practice | Wrong-floor fixes (the problem we target) | Belief + gating (C1) | |
| Low-texture fallback | RoMa v2 dense matches lifted to 3D | Strong published InLoc results | Needs depth for the map images | COLMAP MVS depth offline for blank corridors, or confident ARCore depth (§4 RF-7) | (optional) |
| 4-DoF EKF + gates | Standard estimation | Small, testable math | Tuning | Replay-based tuning (P3/P5) | |
| Multi-hypothesis belief | Gaussian mixture ≤ 6 components + cue fusion + calibration | Cheap on the phone | Over-confidence from correlated cues | Log-linear fusion + fused-posterior recalibration (docs/07 §3.4d) | |
| On-device OCR | ML Kit v2 | Fast and offline | Legibility at VGA ≈ 0.8 m for 25 mm letters | High-resolution captures on prompts (§4 RF-2) | |
| Wi-Fi cue | Throttled scans + passive results | Radio needs no internet | Sparse (4 scans / 2 min) | Soft, optional cue | |
| Stairs/lift events | ARCore height + accelerometer FSM | Published detectors (F1 ≈ 0.9) | ARCore drift on stairs | Relocalize after transitions | |
| IG prompts | Precomputed view signatures + entropy computation | Trivial compute | User compliance | Measured; one-tap fallback | |
| Common-prefix guidance | Route comparison across hypotheses | Trivial compute | A prefix may be short | Report how often a prefix is available; prompt otherwise | |
| Need service | Retrieval + LLM log-prob scoring + conformal + DP | Local models suffice | Calibration needs NeedQA | Annotation plan (§6) | |
| Verification | On-device OCR + server VLM yes/no | Short prompts | False "yes/no" | Calibrated + LTT + one-tap confirmation | |
| AR rendering | The app's OpenGL ES 3 renderer + Depth occlusion | Flat route geometry; one ARCore session owner | Drawing code maintained in the project; depth-from-motion quality | Occlusion is optional | |
| Connectivity | Campus Wi-Fi straight to the server's campus address (D-0081) | No third party on the path; 3 to 9 ms median round trip from the 5th floor (E-05-09) | Off the campus Wi-Fi, the quick tunnel: Cloudflare decrypts the traffic, fixes p50 784 ms on mobile data (E-14-01), and the address changes on a restart (D-0227) | T5 map of every floor; a private tunnel to keep the traffic encrypted end to end | |

---

## 4. Review findings and their resolutions

| ID | Finding | Resolution | Specified in |
|---|---|---|---|
| **RF-1** | Query images were specified at 1024 px, but ARCore's CPU image is 640×480 by default on most devices | **Two-tier capture.** Routine queries use the CPU image (VGA, ~40-60 KB JPEG). For prompts, OCR and low-texture fallback, the app captures an **on-demand ≈1080p frame by reading back the ARCore camera texture** (GPU stream, typically 1080p), or uses a higher-resolution CPU-image camera config if the A56 offers one | docs/06 §2.2, §3.2, §6.2, §8 |
| **RF-2** | Passive OCR on VGA frames reads door plates only within ≈ 0.8 m, so text evidence would be rare during normal walking | Text evidence comes mainly from prompted high-resolution captures and server OCR on high-resolution queries. The legibility model already limits predicted visible text | docs/07 §4.5 |
| **RF-3** | The automatic place graph (detection + SAM 2 + lifting + fusion) is the riskiest engineering chain | Define a **minimum viable place graph**: rooms from door plates + POIs from operator taps + verifier edits + knowledge (hours, timetables). Automatic object detection *adds* objects but nothing depends on it | docs/08 §6 |
| **RF-4** | Publicly releasing images of a college building needs institutional permission | Get **written permission at project start**. Fallbacks: restricted access under a data-use agreement, or release only poses, features, annotations and blurred keyframes | docs/09 §2.2, docs/12 R18 |
| **RF-5** | Public benchmarks (LaMAR, InLoc) need hundreds of GB | Download only the needed subsets (e.g., LaMAR's multi-floor CAB scene, InLoc). Keep a 4 TB external HDD for raw data | docs/11 §2.6 |
| **RF-6** | Recruiting 24 adults *unfamiliar* with the block on a campus | Screen for familiarity ≤ 2/5. Recruit from other departments, blocks and colleges, and first-years early in the semester | docs/09 §6.2, docs/12 R19 |
| **RF-7** | The dense fallback needs depth for map images; ARCore depth is low-resolution | Compute COLMAP MVS depth offline only for low-texture segments, or use ARCore depth where confident. The fallback stays optional | docs/06 §3.3 |
| **RF-8** | Claude Code usage limits slowed research work repeatedly | Use per-member subscriptions, or Max during heavy months. At most 1-2 agents; incremental notes | docs/12 R20 |
| **RF-9** | The C1 motivation depends on aliasing severity in BMSCE | Early **gate G2** with explicit decision rules (§5) | docs/10 P1.4 |
| **RF-10** | Phone-side specifics: undefined ARCore timestamp base, image-holding limits, readback stalls, thermal endurance, single device, dead zones, ergonomics | Harsh mobile review with 16 findings and the T1-T10 test suite | **docs/17** (and docs/04, 06, 08, 10, 11, 12) |

---

## 5. Go/no-go gates (decide early, adjust, never stall)

| Gate | When | Test | If it passes | If it fails |
|---|---|---|---|---|
| **G1 Device capability** | End of P0 (week 1-2) | The mobile test suite T1-T10 (docs/17 §6): ARCore stable on the A56 over a 30-min thermal soak; camera-config report; async texture readback at ≥ 1080p; clock conversion with IMU-ARCore offset < 5 ms; connectivity map | Proceed | Use the ARCore Recording API for mapping frames. Estimate the clock offset via gyro-ARCore cross-correlation. Accept VGA queries with prompted readback only |
| **G2 Aliasing severity** | P1.4 (weeks 3-4) | Baseline wrong-floor rate at look-alike spots on two floors | **≥ 10%:** strong C1 motivation, proceed. **3-10%:** proceed, and broaden C1 to integrity in general (wings, corridors, low texture) | **< 3%:** add a second look-alike block or wing, and evaluate C1 also on public multi-floor data (InLoc DUC1/DUC2, LaMAR). Shift the headline weight to C2-C4 |
| **G3 Map quality** | End of P2 | Registration ≥ 95%, reprojection < 1.5 px, cross-floor contamination = 0, scale error < 1% | Proceed | Extra coverage passes; fixed-pose triangulation; line features; re-scan problem corridors |
| **G4 Approvals** | Before P1.5 (survey) and before P9 (study) | Guide/HOD (and ethics committee if any) approval; data-release permission; total-station access | Proceed | Technical-only evaluation for the capstone, with the study later. Restricted dataset access. Laser-meter ground truth with stated uncertainty |

---

## 6. Resource feasibility

**Hardware:**
- Galaxy A56: in hand.
- College workstation (RTX PRO 4500 Blackwell 32 GB, 64 GB RAM, Windows 11 Pro for Workstations, on the BMSCE campus): confirmed (D-0077). The WSL disk is capped at 300 GB on its NVMe drive; a 4 TB raw-scan archive HDD stays on the laptop side (docs/11 §2.6-2.8). The phone's network path is settled in Step 5 (D-0081).
- Laptop: fine for development.
- Evaluation kit: about ₹4-7k.

**Compute budget:**
- One full map build: about 0.5-1 day of unattended GPU time.
- Serving: one GPU for all online models.
- Mapping and serving are scheduled at different times.

**Person-hours** (estimated, whole team):
| Activity | Person-hours |
|---|---|
| Building scans (S1 + S2 + bridges, ~5 floors) | 16-24 |
| Ground truth (total-station survey + dense capture) | 16-24 |
| Formative study (docs/15) | ~40 |
| NeedQA collection + double annotation (~1,000 needs) | 70-90 |
| Aliased-start trials + prompt experiments | 15-20 |
| User study (24 × 90 min + preparation) | ~50 |
| Implementation, testing and debugging with Claude Code | 600-900 |
| Paper writing and figures | 120-160 |
| **Total** | **≈ 1,000-1,300** |

That is about 4 people × 15-20 h/week. With dependencies and waiting time, it gives the **7-9 month** calendar estimate (docs/10, docs/13).

**Cost:** about ₹25-35k minimum, about ₹45-70k comfortable (if the GPU is arranged). Add ₹15-30k for cloud rental, or ₹1.5-4.5 lakh for a purchased GPU, only if access falls through.

---

## 7. Research feasibility (can the claims be shown?)
| Contribution | Evidence needed | Achievable? | If the result is weaker than hoped |
|---|---|---|---|
| C1 integrity-aware floor belief | Integrity-availability curves; wrong-floor commits with and without the belief | Yes, given enough aliased trials (target ≥ 200) | Report the honest curves. Broaden to corridor/wing aliasing. Add public multi-floor data |
| C2 human-as-actuator prompts | Time-to-correct-commit vs. passive, random, verbal-question, one-tap and coaching conditions | Yes (~120 trials + study) | Still a publishable human-factors comparison (modality study) |
| C3 robust prefixes | Prefix availability + time-to-first-step + wasted walking | Yes (computed from maps + trials) | Report availability statistics; keep as a design element |
| C4 conformal search | Coverage at α, walking cost at equal coverage, certified vs. empirical outcome | Yes (NeedQA + simulation + field trials) | A coverage/cost trade-off curve is still a valid result |
| C5 benchmark | Release with protocols + baselines | Yes, subject to permission (RF-4) | Restricted-access release |

Five separable contributions mean no single negative result sinks the paper.

---

## 8. Conclusion
BeliefNav is **feasible** for this team, with this hardware, at this budget:
- an MVP in about 2-2.5 months;
- a complete research system and evaluation in about 7-9 months part-time.

**Conditions:**
1. Secure GPU workstation access.
2. Obtain approvals (studies, data release, total station) in the first month.
3. Run the gates G1-G4 on schedule and follow their decision rules.
