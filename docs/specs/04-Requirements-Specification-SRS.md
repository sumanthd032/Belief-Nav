# 04: Software Requirements Specification (SRS)

**System:** BeliefNav (capstone title: *A Hybrid Vision-Based Indoor Localization and Intent-Aware Navigation Framework*)
**Scope:** One multi-floor academic block at BMSCE (the evaluation site). The architecture is building-agnostic.
**Conventions:** "shall" = mandatory (MVP or full system as tagged). **[MVP]** marks the minimum demonstrable system; **[FULL]** marks the complete research system.

---

## 1. Stakeholders

| Stakeholder | Needs / concerns |
|---|---|
| **First-time visitors and new students** (incl. people with reduced mobility) | Express a *need* rather than a room number. Trustworthy guidance, never confidently wrong. Step-free routes |
| **Map operator** (project team, later department staff) | A scan protocol that is fast and repeatable, plus short verification work |
| **Building administration / department offices** | Keep hours, timetables and POIs current without touching code |
| **Developers** (team + Claude Code) | Clear module contracts, fixtures, reproducible builds, replayable sessions |
| **Researchers / reviewers / examiners** | Measurable claims (integrity, coverage), ablations, datasets, ethics |
| **Study participants** | Informed consent, privacy (faces/images not retained), safety while walking |

---

## 2. Functional requirements

### FR-CAP: Capture (mapping sessions)
| ID | Requirement | Tag |
|---|---|---|
| FR-CAP-01 | The app shall record ARCore camera poses, intrinsics, timestamps and tracking state for every frame, and CPU images at ≥ 5 fps (docs/08 §3) | MVP |
| FR-CAP-02 | The app shall record IMU (≥ 100 Hz), Wi-Fi scans, and ARCore depth images (when enabled) with the same timebase as frames | FULL |
| FR-CAP-03 | The app shall let the operator tag floor number, stairs start/end, lift door, entrance and POI events with one tap (plus an optional voice note) | MVP |
| FR-CAP-04 | The app shall enumerate and log the device's ARCore camera configurations and select the highest-resolution CPU image that sustains tracking | MVP |
| FR-CAP-05 | A session validator shall report frame drops, tracking-loss spans, blur and floor-label coverage | MVP |

### FR-MAP: Mapping pipeline
| ID | Requirement | Tag |
|---|---|---|
| FR-MAP-01 | The pipeline shall reconstruct a metric, gravity-aligned SfM map from learned local features, with ARCore priors used for pair gating and Sim(3)/gravity alignment | MVP |
| FR-MAP-02 | Pair selection shall prevent cross-floor matches except through staircase-bridge sessions (docs/08 §4.3) | MVP |
| FR-MAP-03 | The pipeline shall produce map QA metrics (registration rate, reprojection error, floor consistency, cross-floor contamination, scale check) and fail loudly on thresholds | MVP |
| FR-MAP-04 | The pipeline shall extract 3D scene-text anchors with normalized strings and legibility distances | MVP |
| FR-MAP-05 | The pipeline shall build an open-vocabulary **affordance-annotated place graph** (floor → area/room → object/POI) with embeddings, captions and affordance suggestions | FULL |
| FR-MAP-06 | The pipeline shall extract a navigation graph (walkable mask → skeleton → graph) with stairs/lift connectors, accessibility flags and widths | MVP |
| FR-MAP-07 | The pipeline shall compute view signatures and localizability `L(n,b)` from a held-out session | FULL |
| FR-MAP-08 | A web tool shall let a verifier accept/edit POIs, objects and graph edges, and attach knowledge (hours, services, timetables) | MVP (POIs, graph) / FULL (objects, timetables) |
| FR-MAP-09 | The pipeline shall emit content-hashed server map stores and client bundles; versions shall be pinned end-to-end | MVP |

### FR-LOC: Localization
| ID | Requirement | Tag |
|---|---|---|
| FR-LOC-01 | ARCore shall be the only on-device tracker. The app shall maintain a ring buffer of timestamped ARCore poses (≥ 3 s) | MVP |
| FR-LOC-02 | The server shall return up to 5 calibrated pose hypotheses from distinct places/floors per query, always including the best candidate of each floor in the retrieval shortlist | MVP |
| FR-LOC-03 | PnP results shall be checked against the ARCore gravity direction (gravity-consistency gate), with covariance estimation | MVP |
| FR-LOC-04 | The app shall estimate the map↔AR transform with a 4-DoF filter using gravity-consistency and Mahalanobis gating (docs/07 §2) | MVP |
| FR-LOC-05 | The app shall maintain a multi-hypothesis belief (≤ 6 components) with a floor variable, spawning/merging/pruning per docs/07 §3 | FULL |
| FR-LOC-06 | The belief shall fuse on-device OCR text evidence against map anchors | FULL |
| FR-LOC-07 | The belief shall fuse opportunistic Wi-Fi evidence when scans are available | FULL (optional at run time) |
| FR-LOC-08 | The app shall detect stair climbs and lift rides without a barometer and update floor hypotheses accordingly | FULL |
| FR-LOC-09 | The app shall expose an integrity state (OK / AMBIGUOUS / DEGRADED / LOST) and commit only under the conditions of docs/07 §3.5 | MVP (single-hypothesis version) |

### FR-ACT: Active disambiguation
| ID | Requirement | Tag |
|---|---|---|
| FR-ACT-01 | When the belief is ambiguous, the app shall compute the information-gain-optimal heading action from view signatures and prompt the user (visual + haptic) | FULL |
| FR-ACT-02 | When the user aligns with the prompt, the app shall send a priority query, including OCR, from that view | FULL |
| FR-ACT-03 | If no informative action exists, the app shall fall back to common-prefix guidance (FR-NAV-04) | FULL |

### FR-NEED: Need understanding
| ID | Requirement | Tag |
|---|---|---|
| FR-NEED-01 | The app shall accept needs by text and speech (English; Kannada input translated server-side) | MVP (text) / FULL (speech, Kannada) |
| FR-NEED-02 | The server shall return a conformal candidate set at the requested α with per-candidate satisfaction probabilities and template explanations | FULL |
| FR-NEED-03 | When the set exceeds K_max, the server shall return one clarifying question with options | FULL |
| FR-NEED-04 | Availability shall account for opening hours and room timetables at query time | MVP (hours) / FULL (timetables) |
| FR-NEED-05 | The system shall support direct named-destination search ("ISE HOD office", "Room 204"), including offline name search from the bundle | MVP |
| FR-NEED-06 | **MVP fallback:** retrieval + LLM ranking without conformal calibration, clearly labelled | MVP |

### FR-NAV: Routing and guidance
| ID | Requirement | Tag |
|---|---|---|
| FR-NAV-01 | Routing shall run turn-aware A* on the line graph with accessibility filters (step-free) | MVP |
| FR-NAV-02 | The server shall compute the expected-cost visiting order over the candidate set (exact DP) and return the plan with the fallback | FULL |
| FR-NAV-03 | Off-route detection shall use cross-track/along-track criteria with hysteresis and trigger replanning | MVP |
| FR-NAV-04 | Under an ambiguous belief, the app shall issue common-prefix egocentric guidance when available (docs/07 §7.1) | FULL |
| FR-NAV-05 | Optional reliability-aware routing (localizability term) shall be switchable for ablation | FULL |

### FR-AR: Rendering
| ID | Requirement | Tag |
|---|---|---|
| FR-AR-01 | The app shall render a world-locked route ribbon, the next-turn arrow and distance when committed | MVP |
| FR-AR-02 | Map corrections shall be rate-limited, and large corrections shown as an explicit "re-aligning" transition | MVP |
| FR-AR-03 | The app shall use ARCore Depth occlusion, showing at most a short dashed through-wall hint | FULL |
| FR-AR-04 | The ribbon's appearance shall encode positional uncertainty. When not committed, egocentric prefix cues shall replace world-locked arrows | FULL |
| FR-AR-05 | A minimap shall show belief ellipses per hypothesis | MVP (single) / FULL (multi) |
| FR-AR-06 | **Glance mode:** world-locked AR when the phone is raised or at decision points; audio (TTS) and haptic turn cues in between; phone-down tolerance with relocalization on raise | MVP |
| FR-LOC-10 | When the server is unreachable (lifts, stairwells, dead zones), the app shall queue the latest relocalization request and send it on reconnection, while local cues keep running | MVP |

### FR-VER: Verification
| ID | Requirement | Tag |
|---|---|---|
| FR-VER-01 | Near a candidate, the app shall run OCR and request server VLM verification with a templated question | FULL |
| FR-VER-02 | Verification outcomes shall update candidate probabilities by Bayes' rule and trigger replanning on failure | FULL |
| FR-VER-03 | The user shall be able to confirm or override ("works / doesn't") in one tap | MVP |

### FR-STUDY: Logging, replay, experiments
| ID | Requirement | Tag |
|---|---|---|
| FR-STUDY-01 | Study mode shall log all belief states, prompts, plans, user actions and timings, with participant IDs and condition | MVP |
| FR-STUDY-02 | ARCore sessions shall be recordable for deterministic replay of the online pipeline | FULL |
| FR-STUDY-03 | The server shall log requests and responses (without images unless consented) with request IDs | MVP |

---

## 3. Non-functional requirements

Targets are **design targets** to be measured in docs/09. Where literature or physics makes a target uncertain, the target is phrased as "report" rather than "achieve".

| ID | Category | Requirement / target |
|---|---|---|
| NFR-ACC-01 | Accuracy | Single-query recall (correct floor and error < 0.5 m / 5°) on held-out BMSCE queries: **report**; target ≥ 70% overall, ≥ 85% in textured areas |
| NFR-ACC-02 | Accuracy | AR registration error at AprilTag checkpoints while navigating (committed): median ≤ 0.35 m, p90 ≤ 0.8 m |
| NFR-INT-01 | **Integrity** | Committed-but-wrong-floor rate ≤ 1% of committed time; committed with error > 2 m ≤ 2% |
| NFR-INT-02 | Availability | Committed during ≥ 85% of navigation time (excluding the first 20 s and lift rides) |
| NFR-INT-03 | Time to correct floor | After cold start or a lift ride, median ≤ 10 s with active prompts |
| NFR-COV-01 | **Coverage** | Empirical conformal coverage on the held-out need test set within [1−α−0.02, 1−α+0.05] for α ∈ {0.05, 0.1, 0.2}, per need class |
| NFR-COV-02 | Efficiency | Median conformal set size ≤ 3 at α = 0.1 |
| NFR-NEED-01 | Outcome | End-to-end need satisfaction (study tasks) ≥ 90%; expected walking distance-to-satisfaction lower than the best greedy baseline (report % reduction) |
| NFR-LAT-01 | Latency | End-to-end fix latency p50 ≤ 400 ms, p95 ≤ 800 ms on campus Wi-Fi |
| NFR-LAT-02 | Latency | Need query p50 ≤ 2.5 s (excluding clarification turns) |
| NFR-PERF-01 | Rendering | ≥ 30 fps during guidance on the Galaxy A56 |
| NFR-BAT-01 | Battery | ≤ 20% drain per 30 min of active guidance (report) |
| NFR-THERM-01 | Thermal | 30 min of continuous guidance on the Galaxy A56 with median ≥ 28 fps and thermal status ≤ MODERATE, using the adaptive policy (docs/06 §6.4) |
| NFR-USE-01 | Usability | SUS ≥ 75. NASA-TLX lower than baseline (report effect size) |
| NFR-PRIV-01 | Privacy | Query images not stored by default. Datasets released only with faces/screens blurred. Consent for study logging |
| NFR-SEC-01 | Security | No provider API keys on the device. TLS + per-device API key. Server reachable only from campus Wi-Fi, through one firewall rule for the API port (D-0081) |
| NFR-REPRO-01 | Reproducibility | Every result is traceable to a map version, model hashes, calibrator versions and the prompt-template version |
| NFR-MAINT-01 | Maintainability | Re-scanning a changed floor and rebuilding takes ≤ 1 working day. POI/hours edits need no rebuild of the visual map |
| NFR-CON-01 | Constraint | Zero building-installed hardware in the deployed system (fiducials only for evaluation) |
| NFR-CON-02 | Constraint | Must work **without a barometer** |

---

## 4. Use cases

### UC-1 Cold start in an aliased corridor [FULL]
- **Actor:** visitor.
- **Precondition:** bundle cached, server reachable.
- **Main flow:**
  1. The user opens the app. ARCore starts tracking.
  2. The first query returns hypotheses on floors 2 and 3 with similar `p_correct`.
  3. The belief has two components. A common route prefix exists, so the app shows "Walk straight ~15 m".
  4. IG selects "door plate on the left". The prompt appears and the user turns. OCR reads "ISE-304".
  5. The floor-3 component reaches weight 0.97 and is committed. World-locked route ribbon appears.
- **Alternate:** no legible text → the next informative view or a short walk. Server unreachable → degraded mode (text-only), clearly labelled.
- **Postcondition:** belief committed; integrity OK.

### UC-2 Need with clarification [FULL]
1. The user says "I'm hungry".
2. The conformal set contains 7 candidates, so the app asks "A full meal or a quick snack/drink?". The user taps "snack".
3. The set becomes {canteen snack counter, vending machine 1F, juice shop}, with probabilities and an order.
4. Navigation starts toward the plan's first item.

### UC-3 Candidate unavailable → replan [FULL]
Near the first candidate, OCR reads "CLOSED" and the VLM verification gives p_yes = 0.08. The candidate's probability drops below 0.2, the DP is re-solved, and the app explains "Counter is closed; the vending machine is 40 m away" and reroutes.

### UC-4 Cross-floor route by lift (no barometer) [FULL]
The route uses a lift. The motion detector flags a ride. On exit, the belief is reinitialized on the served floors, the one-tap floor question appears, text in the lift lobby is read, and the belief commits.

### UC-5 Named destination [MVP]
"Room 204" → name search (offline-capable) → route → AR guidance.

### UC-6 Operator scan and map build [MVP]
The operator follows the docs/08 §2 protocol, uploads sessions and runs `beliefnav-map all`. QA passes, the verifier edits POIs (1-2 h/floor), and the bundle is published.

### UC-7 Admin updates hours or timetables [FULL]
The web tool edits knowledge fields, and the server reloads the knowledge layer without rebuilding the visual map.

### UC-8 User-study session [MVP]
The experimenter selects the participant ID and condition and runs the tasks. Logs are exported, and consent is recorded.

---

## 5. Constraints and assumptions
1. **Device:** Galaxy A56. No barometer. ARCore CPU image 640×480 by default; a higher-resolution stream is to be measured.
2. **Android Wi-Fi throttling** limits online Wi-Fi evidence to ≤ 4 scans per 2 minutes per app in the foreground.
3. **Network:** the server must be reachable (campus Wi-Fi to the server's campus address, D-0081) for relocalization and need queries. Degraded offline mode is defined.
4. **Building access:** scanning and studies require college permission and notices to occupants.
5. **Map staleness:** furniture and poster changes are tolerated (learned features, RANSAC, text evidence ignores unknown strings). Structural changes need a partial re-scan.
6. **Lighting:** mapping sessions at two times of day are recommended to cover day/evening appearance.
7. **Languages:** English signage dominates. Kannada OCR is handled on the server at mapping time; on-device OCR covers Latin script only.
8. **Ethics:** user study with informed consent and the guide's/department's approval; no minors; the right to withdraw.
