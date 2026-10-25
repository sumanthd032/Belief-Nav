# 03: Novelty and Contributions

This is the final claim set after the adversarial novelty audit (`research-papers/05-novelty-audit/NOVELTY_AUDIT.md`, 2026-10-02: nine claims, about 120 works checked, through Sep 2026) and the literature syntheses in `research-papers/01-04/FINDINGS.md`.

**Rule:** the paper claims only what is listed under §2. Everything in §5 is used and cited, never claimed.

---

## 1. Thesis (one paragraph for the paper)

Smartphone AR navigation fails indoors in two systematic ways.
1. In buildings with look-alike floors and corridors, visual positioning is **confidently wrong**: it places the user on the wrong floor with high confidence.
2. People rarely know a destination. They have a **need** that several uncertain places could satisfy.

**BeliefNav** represents both uncertainties explicitly and with calibration, and *acts* on them:
- it commits AR guidance only when floor-level integrity holds;
- it gives instructions that are correct under every live hypothesis;
- it asks the user to point the camera where the information gain is highest;
- it searches the candidate places in the order that minimizes expected walking, with a statistically certified end-to-end outcome.

It runs on a mid-range Android phone with **no barometer** and **no building infrastructure**, and we release a coupled benchmark from a real multi-floor building.

---

## 2. Contributions (what we claim)

### C1: Integrity-aware multi-floor localization for phone AR, without a barometer *(H1-a)*
A **calibrated floor-and-place posterior** for smartphone AR relocalization in buildings that look alike, across floors and within a floor (corridors, wings, junctions). In the PJ block a plain localizer puts 9.3% of fixes on the wrong floor and 32% of right-floor fixes in the wrong place (E-06-04); C1 is evaluated on both kinds of error (G2, D-0109). It fuses:
- server VPR/PnP hypotheses, deliberately including the best candidate from *other* floors;
- map-predicted, **legibility-aware scene-text visibility with negative evidence**;
- opportunistic Wi-Fi under Android throttling;
- ARCore-derived stair/lift events.

The fusion is log-linear, and the **fused** posterior is recalibrated.

An **integrity-gated commitment rule** decides when world-locked AR may be shown. We evaluate **floor-level integrity** (misleading and hazardously-misleading information rates vs. availability, Stanford-style diagrams), with an optional **query-time doppelganger monitor**.
- *Delta vs. closest:*
  - TextInPlace (IROS 2025) re-ranks deterministically.
  - TWC-SLAM (IROS 2025) gates with hard thresholds, on LiDAR robots.
  - LaMAR (ECCV 2022) uses radio priors without a calibrated floor posterior.
  - SignLoc (2025) is a robot with uncalibrated sign cues.
  - Crabb et al. (Sensors 2023) works on a single floor.
  - SAFEVPR (2026) gives conformal VPR acceptance, outdoors.
  - The integrity literature (Zhu et al. 2022; Gupta & Gao 2021) has no phone-AR wrong-floor setting.
- *Evidence:* docs/09 §3.3, §3.6.

### C2: Human-as-actuator active relocalization *(H1-b)*
Over an explicit multi-floor hypothesis set, the phone selects **which direction to point the camera** (or a short step) by **expected information gain per second of user effort**. The observation model uses a **measured per-view localizability map** and text-anchor disagreement between hypotheses. The choice is rendered as an AR/haptic prompt during live navigation. We include the first **user-study comparison of disambiguation modalities**: camera-pointing vs. LangLoc-style IG questions vs. one-tap floor confirmation vs. generic coaching vs. none.
- *Delta vs. closest:*
  - Active localization chooses viewpoints for **robots** (Fox, Burgard, Thrun 1998; Hanlon ICRA 2024; Di Giammarino ECCV 2024; ActLoc 2025).
  - Human-in-the-loop IG uses the person as a **sensor** answering questions (Amoozandeh COSIT 2022; **LangLoc ECCV 2026**).
  - Commercial coaching is fixed text with accuracy thresholds (ARCore Geospatial, ARKit coaching).
  - Navatar (CHI 2012) has users confirm landmarks.
- *Evidence:* docs/09 §3.4, §3.5.

### C3: Hypothesis-robust, information-seeking guidance *(H1-c)*
When the belief is split across look-alike floors or wings, the system issues the **longest egocentric instruction prefix shared by the routes of all likely hypotheses**, anchored in the AR session frame, so the user starts walking immediately. Among the valid prefixes it prefers the one whose predicted views **maximize expected information gain per metre**, so walking itself disambiguates. Cue modes switch from the belief: a world-locked ribbon when committed, a prefix cue when ambiguous, a prompt when no prefix exists.
- *Delta vs. closest:*
  - Shared prefixes exist in **robot contingency planning** over *other agents'* intents (Peters et al., RA-L 2024; branch MPC).
  - Accuracy-adaptive instructions exist (Mulloni MobileHCI 2011), as do uncertainty-adaptive AR (MacIntyre VR 2002; OSGAR ISMAR 2004) and uncertainty displays (Williamson 2006; Burigat & Chittaro 2011).
  - None derives human instructions from competing *self-pose* hypotheses.
- *Evidence:*
  - How often a ≥ 4 m prefix exists in the real building.
  - Time-to-first-step, metres before commitment, wrong turns and wasted walking, vs. "stop and disambiguate first" and vs. "follow the most-likely hypothesis".
  - docs/09 §3.4.

### C4: Conformal *search* for needs, with a certified closed loop *(H2)*
A natural-language need is grounded over an affordance-annotated place graph into **conformal search sets whose efficiency criterion is the expected walking cost to satisfaction** (not set size). These are searched with an expected-cost visiting order. Arrivals are checked by a **phone verifier with measured sensitivity/specificity** (Bayes update + replanning). The whole loop (grounding → search → verification) carries a **Learn-then-Test-certified outcome guarantee**: P(ending at a non-satisfying place or exhausting the set) ≤ α_out.
- *Delta vs. closest:*
  - Conformal need → **room** sets exist for assistive robots (Xu, Kamat, Menassa 2025/26).
  - "At least one acceptable option" CP is standard (KnowNo A3; Conformal LM).
  - Structure- and decision-aware CP exists (Compact Conformal Subgraphs 2026; conformal decision theory 2024/25).
  - Expected-cost ordering with LLM priors exists for robots (Paudel IROS 2026; Kollar & Roy 2009) and for drivers (Ge KDD 2010; Guillet TS 2022).
  - **None uses walking cost from an uncertain start as the conformal efficiency criterion, or certifies the outcome of a human closed loop with an imperfect verifier.**
- *Evidence:* docs/09 §5.

### C5: A coupled real-building benchmark *(H3)*: not pursued in this project (D-0214)
The project evaluates on its own recordings and does not release a benchmark; the claim below stays as future work and is not made in the paper.

**BMSCE-MF + NeedQA-BMSCE**, the first public benchmark that couples, in one real multi-floor building with look-alike floors:
- ARCore smartphone sessions with **survey-grade ground truth**, Wi-Fi/IMU, scene-text anchors and floor-transition labels;
- **natural-language needs annotated with all satisfying places/objects** under time and context.

It comes with integrity, coverage and outcome protocols, and a **calibration-transfer** split (held-out floors, and a second building if possible).
- *Delta vs. closest:*
  - LaMAR, NAVER Labs, ADVIO and SlugTrails (2026) have no needs.
  - DDN/MO-DDN, IntentionNav, CitySeeker and OpenEQA are simulated, outdoor or room-scale, without phone localization.
- *Evidence:* docs/09 §2, §3.8.

### System contribution (supporting)
The end-to-end BeliefNav system on a Galaxy A56 + one edge GPU, built entirely from permissively licensed components. It is evaluated in the wild with **N = 24 within-subjects** against a 2D-map baseline and a conventional point-estimate AR system (docs/09 §6).

---

## 3. Whole-system positioning (feature matrix)

yes = yes · partial = partial · no = no · ? = undocumented (closed commercial system). Based on published descriptions.

| System | No building HW | Commodity phone (no LiDAR/baro) | Continuous AR | Look-alike floors handled | Calibrated / integrity-gated | Active human-in-loop disambiguation | Instructions valid under all hypotheses | Understands needs | Candidate sets w/ guarantee | Expected-cost plan + arrival check | Real-building user study | Public coupled dataset |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Google Live View indoors / commercial VPS (Immersal, MultiSet, Niantic) | yes | yes | yes | ? | ? | no (fixed coaching) | no | no | no | no | n/a | no |
| Yang et al., ISMAR 2025 (BIM + RAG AR agent) | yes | no (iPhone 15 Pro + VPS) | yes | no | no | no | no | partial (named goals) | no | no | yes (N=20) | no |
| UNav, Sensors 2022 | yes | yes | no | no (manual floor) | no | no | no | no | no | no | partial (N=6) | no |
| NavCog3 (TACCESS 2019), ASSIST (2020) | no (beacons) | yes | no / partial | partial (beacons) | no | no | no | no | no | no | yes | no |
| Crabb et al., Sensors 2023 (signs + floor plan) | yes | yes | no | no (one floor) | no | no (asks to pan) | no | no | no | no | partial | no |
| Mulloni et al., MobileHCI 2011 | no (markers) | yes | yes | no | no | no | partial (activity cues) | no | no | no | yes (N=10) | no |
| Navatar, CHI 2012 | yes | yes | no | no | no | partial (user confirms) | no | no | no | no | yes | no |
| LangLoc, ECCV 2026 | yes | n/a (language only) | no | no | no | partial (IG questions; human as sensor) | no | no | no | no | partial (pilot) | no |
| TextInPlace / TWC-SLAM (IROS 2025) | yes | no (robot / LiDAR) | no | partial (re-rank / hard gates) | no | no | no | no | no | no | no | partial (VPR set) |
| Xu, Kamat, Menassa (2025/26), OpenGuide | yes | no (robot) | no | no | partial (CP on rooms) | no | no | yes (need → rooms) | partial (room sets) | partial (robot POMDP) | partial | no |
| DDN / MO-DDN / IntentionNav / CitySeeker | n/a | no (sim / agent) | no | no | no | no | no | yes | no | no | no | partial (sim) |
| **BeliefNav (ours)** | yes | yes (Galaxy A56) | yes | yes | yes | yes (human as actuator) | yes | yes | yes (cost-aware) | yes (certified) | yes (N=24) | yes |

**Fair reading:** no published system covers the full row. But the paper is accepted on C1-C5 *individually* (each with its own evidence), not on the combination. "First to combine" claims are weak with reviewers. Use the matrix in the related-work section, and phrase it as *"to our knowledge"*.

---

## 4. Safe wording and "do not claim" list

| Contribution | Safe wording (use in paper) | Do NOT claim |
|---|---|---|
| C1 | "a calibrated floor-and-place posterior for smartphone AR without a barometer, whose commitment rule bounds the confidently-wrong rate, wrong floor or wrong place" | first text-based / radio-aided / multi-hypothesis indoor localization; first barometer-free floor detection; first confidence for visual localization; first integrity for visual navigation |
| C2 | "the human as the actuator of an information-gain sensing action, selecting where to point the phone over explicit multi-floor pose hypotheses" | first active localization; first human-in-the-loop IG localization (LangLoc, Amoozandeh); first app that tells users to point the camera (commercial coaching); that prompts shorten the time to a correct commit, unless the pilot or the user study shows it (D-0217) |
| C3 | "hypothesis-robust instructions for people: the longest instruction prefix valid under all live self-pose hypotheses, chosen to maximize expected disambiguation" | first uncertainty-adaptive AR (MacIntyre 2002); first accuracy-adaptive navigation instructions (Mulloni 2011); first planning robust to multiple hypotheses (contingency/conformant planning); optimality of the prefix |
| C4 | "conformal *search* sets whose efficiency is the expected walking cost to satisfaction, with a Learn-then-Test-certified outcome for the human closed loop" | first CP for language-conditioned navigation goals; first any-of coverage (KnowNo A3); novel expected-cost DP (Kollar & Roy; Paudel 2026); first multi-candidate routing for humans (taxi/parking/EV) |
| C5 | "to our knowledge, the first benchmark coupling phone-AR localization with survey-grade GT and need queries annotated with all satisfying places, in a real look-alike multi-floor building" | first indoor phone localization dataset; first demand-driven navigation benchmark; first scene-text multi-floor VPR dataset |

---

## 5. Components we use but do not claim (cite them)
- **Metric localization:** hloc coarse-to-fine (Sarlin et al. 2019); MegaLoc retrieval (2025); ALIKED + LightGlue (2023); PoseLib P3P + gravity check; COLMAP 4.x SfM; RoMa v2 dense fallback; ARCore VIO. Client-server VIO fusion: Lynen et al. (IJRR 2020).
- **4-DoF map↔AR EKF with gating:** standard estimation. Turn-aware line-graph routing: Winter (2002).
- **Expected-cost DP over visit orders:** Kollar & Roy (2009); Stein et al. (2018); Paudel et al. (2026).
- **Any-of conformal construction:** KnowNo Appendix A3 (2023); Conformal LM (2024).
- **Mondrian CP; Learn-then-Test:** Angelopoulos et al.
- **Open-vocabulary scene graphs:** ConceptGraphs, HOV-SG, Clio, KeySG, OpenFunGraph. Ours is called an **"affordance-annotated place graph"**, not a "functional 3D scene graph".
- **Localizability-aware routing (N6):** an *ablation*, positioned against ActLoc (2025), Fisher information fields (2019-20), simplest/reliable paths (2003/2007) and Navatar's landmark detours.
- **"Dual-belief" architecture (N1):** used as the architecture name only. Coupling is claimed only if docs/09 §3.7 shows gains over factored policies.

---

## 6. Venue-specific framing
**Status (D-0219).** No venue is chosen and no paper is in the current plan; the claims serve the capstone report, and these framings are kept for a later paper.
- **IMWUT (flagship):** all of C1-C5 + system. The story is "a phone that knows when it doesn't know which floor you're on, and still gets you to what you need". The headline is H1 (C1-C3) with the modality study, then H2 (C4) and H3 (C5).
- **ISMAR (alternative or second paper):** C1 + C3 (integrity-aware AR guidance and hypothesis-robust cues) + C2 as an AR interaction technique, with a focused study. Needs appear only as the application scenario, because language-goal AR navigation is already at ISMAR 2025 (Yang et al.).
- **NeurIPS D&B (optional):** C5 with baselines on both halves.

---

## 7. Residual risks and required evidence
| Risk | Mitigation (experiment) |
|---|---|
| "Active Markov localization with a human; incremental" (C2) | Prompt compliance/latency, fitted effort model, calibrated IG (predicted vs. realized entropy drop), modality comparison |
| "Prefix is obvious / rarely available" (C3) | Prefix-availability statistics in BMSCE; benefit vs. MLS and stop-first baselines; IG-prefix vs. plain LCP |
| "Sensor fusion engineering" (C1) | Fused-posterior calibration, integrity diagrams, per-cue ablations, cross-day drift |
| "Re-parametrised conformal score" (C4) | Walking-cost savings at equal coverage; certified-vs-empirical outcome; per-class coverage |
| "Single building" (C5) | Several look-alike floors + held-out floor transfer; second building if access allows |

**Technical safeguards built into the method (docs/07):**
1. A verifier-aware Learn-then-Test certification of the whole closed loop, which covers verifier false positives and stop-rule selection effects (§6.4).
2. Calibration of the *fused* floor posterior, because the cues are correlated (§3.4d).
3. Search-cost-aware conformal sets (§5.3b).
4. The information-seeking common prefix (§7.1).

**Mandatory citations:** LangLoc (ECCV 2026), Paudel et al. (IROS 2026), KnowNo Appendix A3, SAFEVPR (2026), Compact Conformal Subgraphs (2026), contingency games (RA-L 2024), HOV-SG, OpenFunGraph, Words into World, SlugTrails, Yang et al. (ISMAR 2025), Mulloni (2011), Navatar (2012), Amoozandeh (COSIT 2022).

**Scoop watch** (monthly arXiv alerts until submission):
- ETH Zürich (Pollefeys/Barath/Blum: LangLoc, ActLoc, OpenFunGraph);
- U. Michigan (Xu/Kamat/Menassa);
- UC Santa Cruz (Manduchi: SlugTrails, PALMS+);
- George Mason (Stein: LLM-informed search).

---

## 8. Project goal
**Goal:** *reliably get a person from a need to a place that satisfies it*, in an unfamiliar multi-floor building, using only their phone. Uncertainty about **where they are** and **where the need can be met** is quantified, calibrated and actively reduced, with the human in the loop.

**Title:** *A Hybrid Vision-Based Indoor Localization and Intent-Aware Navigation Framework*.
- **"Hybrid"** means two things: geometric + semantic + human-in-the-loop localization, and on-device + edge computation.
- **"Intent-aware"** means need-driven navigation with calibrated candidate sets and verification.
