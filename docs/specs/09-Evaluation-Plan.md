# 09: Evaluation Plan (Datasets, Metrics, Baselines, Ablations, User Study)

The evaluation is designed so that **every claim in docs/03 maps to at least one experiment**, with baselines, ablations, calibrated uncertainty, and statistics that reviewers at IMWUT/ISMAR expect.

---

## 1. Research questions

| RQ | Question | Contribution tested (docs/03) | Section |
|---|---|---|---|
| RQ1 | Does the BeliefNav localization pipeline outperform classic and standard hloc baselines on single queries and sequences? | Foundation (not claimed as novel) | §3.2 |
| RQ2 | Does the calibrated multi-cue floor belief with integrity-gated commitment reduce *confidently wrong* localization (wrong floor or wrong place on the right floor) at equal availability? | **C1** | §3.3, §3.6 |
| RQ3 | Do information-gain camera-pointing prompts and information-seeking common-prefix guidance reduce time-to-correct-floor versus passive, random, verbal-question, one-tap and generic-coaching alternatives? | **C2, C3** | §3.4, §3.5 |
| RQ4 | Do search-cost-aware conformal sets keep coverage while reducing expected walking, and does the certified closed loop (search + verifier) meet its outcome guarantee? | **C4** | §5 |
| RQ5 | End to end, does the full system improve success, time, errors, workload and trust for real users versus (a) a 2D-map baseline and (b) a conventional point-estimate AR system? | **System (C1-C4)** | §6 |
| RQ6 | Do the calibrations transfer to held-out floors/buildings, and what does the system cost (latency, bandwidth, battery)? Where does it fail? | **C5** + systems | §3.8, §7 |

---

## 2. Datasets

### 2.1 Public benchmarks (sanity checks and comparability)
- **InLoc** (Taira et al., CVPR 2018). Indoor, **two similar floors (DUC1, DUC2)**, single images with dense RGB-D database. Used for RQ1 (single-query accuracy) and a cross-floor confusion analysis (how often the top fix lands on the other floor).
- **LaMAR** (Sarlin et al., ECCV 2022). Phone (and HoloLens) query **sequences** in large indoor/outdoor buildings, with radio signals. Used for RQ1 (sequence localization) and as an external test of the belief filter with Wi-Fi/Bluetooth cues where available.
- Optionally **NAVER LABS indoor datasets** (Lee et al., CVPR 2021) for crowded department-store floors.

Benchmark choices and current SOTA numbers are taken from `research-papers/01/FINDINGS.md` at writing time.

**Scope (D-0214).** The evaluation runs on the PJ block recordings already collected: the S1 map sessions, the held-out S2 walks, the route walks, the field-test sessions and the tag survey of October 2026. The survey-grade ground truth, the new query sequences, the NeedQA collection and the public release described in §2.2 and §2.3 are not pursued; ground truth is the map-registered pseudo ground truth with the surveyed tags as checkpoints (§3.1), and need search is measured on the checked model-drafted needs (D-0203, D-0211). The two sections below stay as the design for future work.

### 2.2 BMSCE-MF (new, released): multi-floor, aliased, phone-only localization dataset
| Split | Content |
|---|---|
| **Map** | S1 sessions per floor + staircase bridges + lift lobbies (images, ARCore poses, intrinsics, IMU, Wi-Fi, depth, annotations) |
| **Held-out S2** | Same coverage at a different time/day. Used for localizability estimation and calibrator training (never in the map) |
| **Query Q** | 40-60 short sequences (30-90 s) starting at **aliased spots** (top-decile aliasing score, docs/08 §8), with random initial headings, some with lift/stair transitions, at day and evening |
| **Checkpoints** | 20-30 AprilTags surveyed into M, visible along query routes (evaluation only) |

**Ground truth** (independent of the evaluated pipeline, following Brachmann et al., ICCV 2021).
- **(a) Control network.** Survey 8-15 control points per floor plus 4-6 per staircase with a **total station** (±5 mm; borrow one from the Civil Engineering department), referenced to one building frame. Mount AprilTags (tag36h11, 16 cm) on a subset. Measure the inter-floor offset through the stairwell. Fallback without a total station: laser distance meter + tape + floor-plan dimensions, reporting the larger uncertainty.
- **(b) GT reconstruction ≠ evaluated map.** Build the GT model from a **separate dense capture** (full-resolution stills, all frames, RoMa v2/ALIKED+LG matching, BA with control points as constraints). Evaluate the deployable map (keyframes, ARCore priors) against it.
- **(c) Query GT.** Register every query frame into the GT reconstruction offline (all frames, full BA, VIO priors). Validate on frames where a surveyed tag is visible (tag PnP gives an independent pose). Report the pseudo-GT error distribution (target < 3-5 cm, < 0.5°), and use **no threshold tighter than ~3× that error**.
- **(d) Discrete labels.** Floor ID, place/segment ID, and transition-event timestamps (capture-app taps, checked against video).

**Release.** Faces/screens blurred; datasheet; CC BY-NC 4.0 for data, an OSI license for code. A public release of building imagery requires **written permission from the college** (requested at project start). Otherwise: a restricted-access release under a data-use agreement, or a release of poses, features, annotations and blurred keyframes only.

### 2.3 NeedQA-BMSCE (new, released): natural-language needs grounded in a real building
- **Collection.**
  - 800-1,200 needs written by students and staff in free form from scenario cards (persona × time of day × situation), e.g., "parent visiting at 4 pm", "first-year with a laptop at 7 pm".
  - Plus all needs spoken during the user study (with consent).
  - Languages: English, plus a Kannada/Kanglish subset.
- **Annotation.** For each (need, context time), annotators mark **all** satisfying nodes in the verified scene graph using a web tool (search + map + node cards). Each item is annotated by two annotators, with adjudication of disagreements. Agreement is reported with Krippendorff's α using a set distance (MASI).
- **Need classes** (for Mondrian calibration): basic (food/water/restroom), academic/admin, medical/safety, comfort (quiet/seat/charge/Wi-Fi), named-entity (person/office).
- **Splits:** train 30% (score calibrator) / cal 30% (conformal) / test 40%. The split is **by scenario template and annotator**, to avoid leakage.

---

## 3. Localization experiments

### 3.1 Metrics
- **Recall** at (0.25 m, 2°), (0.5 m, 5°), (1 m, 10°) **and correct floor**: standard thresholds, plus the floor condition.
- **Wrong-floor rate:** the fraction of returned top fixes on the wrong floor, overall and within aliased spots.
- **Wrong-place rate:** the fraction of returned top fixes on the right floor but more than 2 m from the true position (look-alike corridors, wings and junctions).
- **Integrity** (belief level, over time):
  - *misleading-information rate* = P(committed ∧ (wrong floor ∨ error > 2 m));
  - *availability* = P(committed).
  - Both are plotted as **integrity-availability curves** by sweeping the commit threshold.
- **Time-to-correct-commit (TTC):** from cold start or a transition to the first committed, correct belief.
- **Calibration:** reliability diagrams + ECE for `p_correct`, and NEES for pose covariances.
- **AR registration error at checkpoints:**
  1. Detect the AprilTag in the live frame and get its true camera-relative pose via PnP.
  2. Compare it with the system's predicted tag position `T_{C←M} · tag_M`.
  3. Report the metric error in metres (median, p90). This is computed automatically from logs.

### 3.2 RQ1: pipeline accuracy (single query, sequences)
| System | Description |
|---|---|
| B-classic | Classic configuration: NetVLAD (full resolution) → SuperPoint+LightGlue → PnP on an SfM map, single best hypothesis |
| B-hloc | hloc best practice: NetVLAD/SALAD → SuperPoint+LightGlue → PnP, single hypothesis |
| Ours-SH | Our server pipeline (MegaLoc + ALIKED/LightGlue + gravity-checked PnP), single hypothesis |
| Ours-MH | Same pipeline returning calibrated multi-hypotheses (evaluated as top-1 and oracle-top-k) |

Run on BMSCE-MF Q (the held-out PJ queries). Public data (LaMAR CAB) enter through the model choice of §2 and E-09-03, not as RQ1 rows (D-0217). Report accuracy, latency and wrong-floor rate.

### 3.3 RQ2: aliasing-aware belief (on Q sequences, replayed deterministically from logs)
- **Ablations:** −multi-hypothesis (commit to the best fix), −gravity gate, −text evidence, −Wi-Fi evidence, −motion events, −`p_D` (no negative evidence), −all non-visual cues.
- **Report:** integrity-availability curves, TTC, wrong-floor-commit counts, with 95% bootstrap CIs over sequences.
- **Optional, if a second phone is available:** a barometer-on vs barometer-off comparison, to position the barometer-free design.

### 3.4 RQ3: active disambiguation
**Status (D-0219).** Only the simulation run (E-13-03) is in the current plan; the field protocol below, the pilot and the repetition in the user study are kept for a later paper.
- **Protocol.** 20 aliased start spots × 3 conditions × 2 operators (team members, blinded to the condition order), with randomized order:
  - **Passive:** the user just walks the route prefix.
  - **Random prompt:** a random heading from the same action set.
  - **IG prompt:** the docs/07 §4 action.
- **Measures:** TTC, number of prompts, success within 30 s, and extra metres walked.
- **Analysis:** mixed-effects model with spot as a random effect.
- **Repeated in the user study (§6)** for ecological validity.
- **Pilot first.** Three to four participants, six spots, the three conditions in rotation (docs/18), to size this comparison and check that people follow the prompts.

### 3.5 Disambiguation-modality comparison (novelty audit, angle 3; an IMWUT/ISMAR ingredient)
**Status (D-0219).** Not in the current plan; kept for a later paper.
- **Design.** Within-subjects (N = 16-24, same participants as §6 or a separate session), from aliased starts. Five conditions:
  - (a) **IG camera-pointing prompt** (ours);
  - (b) **verbal/tap question** chosen by IG (LangLoc-style: "Which room number is on the door to your left?"), with human answer reliability modelled;
  - (c) **one-tap floor confirmation** ("Which floor are you on?");
  - (d) **generic coaching** ("Look around slowly", ARCore/ARKit-style);
  - (e) **none** (passive).
- **Measures:** time-to-correct-commitment, wrong commitments, answer accuracy (b, c), compliance, NASA-TLX, preference.
- **Why.** The closest prior work (LangLoc ECCV 2026; Amoozandeh COSIT 2022) uses the human as a *sensor* (answers). Ours uses the human as an *actuator* (points the camera). No published user study compares these.

### 3.6 Integrity evaluation (novelty audit, angle iii)
- **Stanford-style diagram:** error vs. protection level (PL from the committed component's covariance) at **metric level** and **floor level**. Rates of misleading information (MI) and hazardously misleading information (HMI = committed wrong floor, or error > alert limit 2 m). Availability.
- **Conditions:** with and without the multi-cue belief, with and without the query-time doppelganger monitor (angle 4).
- Wilson confidence intervals on small rates; enough aliased events must be collected (target ≥ 200 committed-episode starts).
- **Report** (S11.5): `beliefnav_eval.integrity` runs simulated logs, the phone's guidance event logs and live localization reports through the engine and gives, per committed tick and per committed episode, the wrong-floor and wrong-place rates separately (D-0109), with Wilson intervals, the availability and the points of the diagram. The protection level is the engine's own bound, `horizontal_error_m` in the belief summary: the semi-major axis of the camera's 95% horizontal error ellipse under the committed hypothesis, the quantity the commit rule tests. A tick misleads when its floor is wrong or its error exceeds the protection level, and is hazardous when it is wrong by more than the alert limit while the protection level is within it. For guidance logs the truth is the floor from the ARCore height and a heading and offset fitted to the right-floor answers, so place errors are measured against the server's own consensus, a weaker reference than surveyed tags.

### 3.7 Coupling test (needed only if the "dual-belief" coupling is claimed, N1)
- **Factored policies:** localize first, then search (pose-only VoI); search assuming the MAP pose (need-only).
- **Joint policy:** one action can reduce both beliefs, e.g., a verification photo at a candidate also relocalizes, or a candidate order passes high-localizability views.
- **Measures:** walking-time regret, wrong-floor arrivals, questions/prompts per task. If the joint policy shows no gain, report it honestly and keep the architecture claim only.

### 3.8 Calibration transfer (novelty audit, angle 5)
Hold out one floor (or a second building if available). Test whether the fix calibrator π, the cue weights, the IG observation model and the need-CP threshold stay valid. Remedy with Mondrian (per-floor/per-building) or weighted conformal prediction.

---

## 4. Systems sub-experiments
- **Pair-gating QA:** cross-floor contamination with and without gating (docs/08 §4.3). This shows the mapping-side doppelganger risk is real and solved.
- **Text read-rate vs distance and angle** for ML Kit on the A56 (P5.4). This sets the legibility model.
- **Motion-event detection:** precision and recall of stairs and lift-ride detection on recorded transitions.

---

## 5. Need-understanding and search experiments (RQ4)

### 5.1 Metrics
- **Empirical coverage:** P(C ∩ Y ≠ ∅), overall and **per need class** (conditional coverage), at α ∈ {0.05, 0.1, 0.2}.
- **Efficiency:** mean and median set size, singleton rate, clarification rate.
- **Ranking:** AUROC of `s̃`, top-1 accuracy, MRR.
- **Calibration:** ECE of `p_c`.

### 5.2 Baselines
1. **Keyword-cat:** keyword dictionary + LLM category classifier + linear distance/opening-hours score. A rule-based baseline typical of deployed indoor apps.
2. **Embed-NN:** dense retrieval top-1 / top-k.
3. **LLM-top1:** same scorer, take the argmax.
4. **LLM-topk:** fixed k = 3.
5. **Ours-CP:** conformal set, with and without Mondrian.
6. **Ours-CP+clarify.**

### 5.3 Search policy (simulation + field)
- **Simulation:** for each test need, sample availability states (hours/timetables exact at the context time, other priors from the knowledge layer) and start places from realistic belief samples. Simulate walking under each policy:
  - DP (ours);
  - nearest-first;
  - highest-p-first;
  - best p/d ratio;
  - LLM-top1 then fall back to the help desk.
- **Simulation metrics:** expected distance-to-satisfaction, P(fallback), mean visits.
- **Guarantee check:** the empirical bad-outcome rate (ended at a non-satisfying place, or exhausted the set) vs the **Learn-then-Test certified level** α_out (docs/07 §6.4), with and without one-tap user confirmation.
- **Search-cost-aware conformal vs. size-minimal conformal:** expected walking cost **at equal coverage**, mean set size, and coverage per need class and time slot (docs/07 §5.3b).
- **Field validation:** 30 staged trials, with candidates made unavailable by placing "closed" cards (approved by the building).

### 5.4 Verification
- **Data:** a labelled frame set (open/closed, object present/absent/out-of-order), about 300 frames.
- **Metrics:** sensitivity and specificity, compared across VLM-only, OCR-only and combined.

---

## 6. End-to-end user study (RQ5)
**Status (D-0219).** Not in the current plan; kept for a later paper.

### 6.1 Design
- **Within-subjects, 3 conditions, N = 24.** A Latin square covers all 6 condition orders × 4.
- Three **matched route sets** (A/B/C) of equal difficulty (distance, turns, floor changes, aliased start), counterbalanced with conditions.

| Condition | Description |
|---|---|
| **BASE** | 2D floor-plan map with a blue dot from our localization (point estimate), name/category search (keyword-category intent) |
| **CONV** | AR guidance + point-estimate localization (no belief, no active prompts) + LLM top-1 need resolution. This represents a conventional, state-of-practice AR navigator |
| **FULL** | BeliefNav: belief + active prompts + robust guidance + conformal needs + expected-cost search + verification |

### 6.2 Participants
- 24 adults unfamiliar with the block, **screened for self-rated familiarity ≤ 2/5**: students from other departments, blocks or colleges, first-years early in the semester, and visitors. Aged 18+, with normal or corrected vision.
- **Covariate:** Santa Barbara Sense of Direction (SBSOD).
- Recruitment through notices. Compensation: a small voucher.

### 6.3 Tasks (per condition, about 25 min)
1. **T1, within-floor need** (e.g., "find somewhere to refill your water bottle").
2. **T2, cross-floor need from an aliased start**, the app opened fresh (e.g., "you need to print 2 pages").
3. **T3, need whose first candidate is unavailable** (staged "closed" card; e.g., "get a snack").

### 6.4 Measures
- **Objective:**
  - success (reached a satisfying place);
  - completion time;
  - distance walked (ARCore trajectory);
  - wrong-floor entries and wrong turns (observer-coded + logs);
  - help requests;
  - time to first movement.
- **Subjective (after each condition):**
  - NASA-TLX (raw);
  - SUS;
  - trust in automation (Jian et al. 2000 scale);
  - perceived transparency of uncertainty (custom 5-item Likert, piloted);
  - a single ease question (SEQ) per task.
- **Qualitative:** a semi-structured interview at the end, analysed with reflexive thematic analysis (two coders).

### 6.5 Procedure
Consent → SBSOD → app training on a practice route (5 min) → 3 condition blocks (each: 3 tasks + questionnaires) → interview. Total about 90 min. An experimenter shadows the participant for safety and does not help unless asked; asking for help is logged.

### 6.6 Analysis
- **Continuous outcomes** (time, distance): linear mixed-effects models on log values. Condition is a fixed effect; SBSOD is a covariate; participant and route set are random intercepts. Planned contrasts: FULL vs CONV, FULL vs BASE.
- **Binary and count outcomes** (success, wrong-floor entries): GLMMs (logistic / Poisson).
- **Questionnaires:** Friedman tests + Wilcoxon signed-rank tests with Holm correction, reporting effect sizes (r).
- **Power:** N = 24 detects within-subject effects of d_z ≈ 0.6 with power ≈ 0.8 at α = 0.05 in paired comparisons, which suits the large expected effects on wrong-floor errors and time. A pilot (n = 3-4) is used to refine estimates.

### 6.7 Ethics
- Informed consent and the right to withdraw. No images stored except consented session recordings.
- Logs are pseudonymized.
- Approval from the guide and department (and the institutional ethics committee if available). Compliance with India's DPDP Act 2023 for personal data.

---

## 7. System cost and failure analysis (RQ6)
- **Latency breakdown:** phone encode, network, retrieval, matching, PnP, filter.
- **Bandwidth per minute.**
- **Battery drain per 30 min** (Android BatteryManager) and thermal state.
- **GPU memory and throughput** with concurrent users (1, 4, 8 simulated clients).
- **Failure taxonomy:** a manually coded set of 50 failure episodes (e.g., glass walls, crowds, blank corridors, lift lobbies, OCR misreads), with representative figures.

---

## 8. Reporting standards
- Report every number with its CI (bootstrap over sequences, participants or needs).
- Ablations change **one** factor at a time from FULL.
- All configs, model hashes, prompt-template versions and map versions are logged and released.
- Negative results (e.g., when Wi-Fi does not help) are reported.
