# BeliefNav: Implementation Steps

The whole project is built in **Step 0 plus fifteen steps**. When Step 15 is done, BeliefNav is complete: the app, the server, the mapping pipeline, Map Studio, the mapped building, the datasets, the evaluation, the user study, the paper and the release.

Each step has a clear goal, a list of sub-tasks, a concrete outcome, tests that decide when it is done, and a **Review and adapt** section that is filled in when the step closes. The review is where we look at what really happened and change the later steps if needed. The plan is a starting point, not a contract: changes are expected, and every change is recorded in `DECISIONS.md`.

Task IDs such as `P1.4` refer to `docs/10` (the task catalogue with acceptance tests). Claims C1 to C5 are defined in `docs/03 §2`.

---

## How a step runs

1. **Start (`/step-start N`).** Claude reads `HANDOFF.md`, this step and the latest step report in `DECISIONS.md`. It checks the system (`tools/sysmon.sh`), then presents a short plan and **every question it needs answered** (keys, files, machine details, choices). Work begins only after the team answers.
2. **Work.** Sub-tasks are done in order, tests first where possible. Every finished sub-task, large or small, is committed with a Conventional Commit message, for example `feat(belief): add mixture spawn and merge (S2.3)`. Decisions made along the way are added to `DECISIONS.md` as they happen. `HANDOFF.md` is updated whenever a session might end.
3. **Close (`/step-close N`).** All acceptance tests are run and their output kept. Claude writes the step report in `DECISIONS.md` (what was built, results, problems, system state, decisions) and a teaching note in `docs/notes/step-NN.md` for the whole team (D-0032), fills in the step's **Review and adapt** section here, updates later steps if the review changes them, updates `HANDOFF.md`, commits, and gives the team a complete summary. The next step starts only after the team has read the summary.

Rules that apply to every step are in `CLAUDE.md` (frames, timestamps, no magic numbers, pinned versions, tests gate done, calibrated probabilities, privacy, map versions, GPU memory, data paths, writing style).

---

## Overview

| Step | Title | Machine | Spec tasks | Claims | Rough size |
|---|---|---|---|---|---|
| 0 | Repository and working system | Laptop | n/a | n/a | 1 to 2 days |
| 1 | Core foundations and shared contracts | Laptop | parts of P0.4 | n/a | 1 to 2 weeks |
| 2 | Localization belief engine in simulation | Laptop | P4.2, P4.3, P5.3, P6.2, P6.3 (simulation parts) | C1, C2, C3 | 2 to 3 weeks |
| 3 | Need engine in simulation | Laptop | P7.3, P7.4, P7.5 (simulation parts) | C4 | 2 weeks |
| 4 | Android app foundation, design system and capture mode | Laptop + phone | P0.5, P1.1 | n/a | 3 weeks |
| 5 | GPU server setup | **GPU server** | P0.1 to P0.4 | n/a | 1 to 2 weeks |
| 6 | First scans, decisive experiment and formative study | Server + phone | P1.2 to P1.5 | C1 motivation | 2 to 3 weeks |
| 7 | Offline mapping pipeline | Server | P2.1 to P2.6, P5.1, P5.2, P6.1 | n/a | 3 to 4 weeks |
| 8 | Map Studio | Laptop + server | P2.5 (tool), P7.2 (base) | C5 support | 2 to 3 weeks |
| 9 | Localization service and evaluation harness | Server | P3.1 to P3.6 | C1 support | 2 to 3 weeks |
| 10 | Android runtime MVP on one floor | Phone + server | P4.1 to P4.5 | MVP (M1) | 3 weeks |
| 11 | Multi-floor belief and active disambiguation, live | Phone + server | P5.3 to P5.6, P6.1 to P6.4 | C1, C2, C3 (M2) | 3 to 4 weeks |
| 12 | Need understanding, live | Phone + server | P7.1 to P7.5 | C4 (M3) | 3 to 4 weeks |
| 13 | Full offline evaluation (reduced, D-0214) | Server | P8.3 | offline evidence for C1 to C4 | about 1 week |
| 14 | Hardening, accessibility review and user study | All | P9.1 to P9.3 | System (M4) | 4 to 5 weeks |
| 15 | Paper, release and final handover | Laptop | P10 | All | 4 weeks |

**Machine boundary.** Steps 0 to 4 need only this laptop (and the phone in Step 4). From Step 5 on, the GPU server is needed. Once the team confirms the machine, Step 5 sets it up completely.

**Milestones.** M1 (MVP, end of Step 10): single-floor AR navigation to named places. M2 (end of Step 11): multi-floor belief, wrong-floor detection, active prompts. M3 (end of Step 12): need, plan, verify. M4 (end of Step 14): datasets, ablations, user study; ready for submission.

**Gates** (`docs/16 §5`). G1 device capability: Step 4 (T5 in Step 5). G2 aliasing severity: Step 6. G3 map quality: Step 7. G4 approvals: before the formative study (Step 6) and before the user study (Step 14).

---

## Calendar and parallel work

Done one after another, the step sizes above add up to about **38 to 51 weeks**. Several steps can overlap, which brings the critical path down to about **30 to 38 weeks**:

| Overlap | Why it is safe |
|---|---|
| Step 3 alongside Step 2 | Both need only Step 1; one is Kotlin (phone engine), the other Python (need engine) |
| Step 5 as soon as the GPU machine is confirmed, even during Step 4 | Server setup does not touch the app |
| Step 4 device tests (S4.8) alongside Step 5 | Step 6 needs only the G1 capture-path decision |
| Step 7 pipeline work (S7.0 to S7.8) before Step 6, on public, home and corridor data (D-0093) | The stages are tested on data with known answers; the two MVP floors (S7.9, D-0097), localizability (S7.10) and G3 wait for the Step 6 scans, and the rework items of D-0093 are checked then |
| The Step 5 network test (S5.6) at the campus visit with the Step 4 field tests (D-0090) | The server is ready; only the measurement from the building remains, and Step 6 needs it first |
| The Step 6 scans of floors 5 and 6 on the same visit as the field tests (D-0099) | The floor 5 pilot is validated on site before the other scans; if a field test changes the capture settings, the affected scans are taken again |
| Step 8 (Map Studio) alongside Step 9 (localization service) | Different code bases; both read the same map store |
| NeedQA collection (part of Step 13) alongside Steps 11 and 12 | It is people work: writing and annotating needs |

**People work that can start any time** (no code, no machine): collecting floor plans, room lists, opening hours and class timetables for the block; preparing the formative-study forms (`docs/15`); asking the Civil Engineering department about a total station; printing AprilTags.

**Rough calendar** (starting mid-October 2026, with the overlaps): MVP (M1) around February to March 2027; complete system (M3) around April to May 2027; user study and evidence (M4) around June to July 2027. The IMWUT cycle of **1 August 2027** is realistic; 1 May 2027 is not. The capstone review dates may need an earlier demonstration (for example the Step 4 app on mock data or the Step 10 MVP); the plan is adjusted once those dates are known.

Only one Claude Code session runs at a time (D-0031), so coding steps are interleaved rather than run in parallel; the overlaps above save calendar time mainly through people work running alongside the coding.

---

## Status board

| Step | Status | Started | Closed | Report |
|---|---|---|---|---|
| 0 | Done | 2026-10-11 | 2026-10-11 | D-0030 |
| 1 | Done | 2026-10-11 | 2026-10-11 | D-0043 |
| 2 | Done | 2026-10-11 | 2026-10-11 | D-0051 |
| 3 | Done | 2026-10-11 | 2026-10-11 | D-0058 |
| 4 | Done (field tests carried, D-0072) | 2026-10-11 | 2026-10-11 | D-0073 |
| 5 | Done (network test carried, D-0090) | 2026-10-12 | 2026-10-12 | D-0091 |
| 6 | Done (G1 field tests and the formative study carried, D-0110) | 2026-10-15 | 2026-10-16 | D-0111 |
| 7 | Done (G3 misses and P2.4 carried, D-0128) | 2026-10-12 | 2026-10-16 | D-0129 |
| 8 | Done | 2026-10-16 | 2026-10-22 | D-0141 |
| 9 | Done (P3.6 carried, D-0143) | 2026-10-22 | 2026-10-23 | D-0157 |
| 10 | In progress (D-0164 to D-0167) | 2026-10-23 | | |
| 11 | In progress (D-0188 to D-0190) | 2026-10-24 | | |
| 12 | In progress (D-0200 to D-0203) | 2026-10-25 | | |
| 13 | Done (visit reruns and floor 6 transfer carried, D-0216) | 2026-10-25 | 2026-10-25 | D-0215 |
| 14 | Not started | | | |
| 15 | Not started | | | |

---

## Step 0: Repository and working system

| | |
|---|---|
| **Machine** | Laptop |
| **Depends on** | The research archive (`BeliefNav-research`) |
| **Spec tasks** | none |
| **Rough size** | 1 to 2 days |

**Goal.** A clean, private implementation repository that any teammate or Claude session can open and understand, with rules that are enforced by tools rather than memory.

**Why first.** Everything later depends on shared documents, a decision log and working rules. Setting them up first avoids drift.

**Sub-tasks.**
- **S0.1** Create `~/Projects/Belief-Nav`, git settings (`.gitignore`, `.editorconfig`, `.gitattributes`).
- **S0.2** Tooling: `tools/check_text.py` (rejects em dashes, en dashes and emoji), git hooks (Conventional Commits, no co-author lines, no large files, no secrets), `tools/sysmon.sh`, `tools/install-hooks.sh`.
- **S0.3** Copy the specification set into `docs/specs/`, normalize it (no em dashes or emoji marks, decision IDs `D-NNNN`), add an index.
- **S0.4** Write `PROJECT.md`, `ARCHITECTURE.md`, `STEPS.md`, `DECISIONS.md` (founding decisions D-0001 to D-0016 plus the decisions of this step), `HANDOFF.md`, `README.md`, `CLAUDE.md`.
- **S0.5** Write `UX.md` and design the logo and brand colours (`design/brand/`).
- **S0.6** Write `EXPERIMENTS.md`, `PRIVACY.md`, `THIRD_PARTY.md`, `SERVER_REQUIREMENTS.md`, `versions.md`.
- **S0.7** Claude Code project settings (attribution off) and the skills `/step-start` and `/step-close`.
- **S0.8** CI workflow (style check now; tests are added by later steps).
- **S0.9** GitHub: create the private repository `sumanthd032/Belief-Nav` and push. Rename the research repository to `BeliefNav-research` and mark it as the read-only archive.

**Outcome.** The repository with all documents, tooling, CI and the brand.

**Done when.**
- The hooks reject a commit with an em dash, an emoji, a co-author line or a bad subject (tested by hand and recorded).
- `tools/check_text.py --all` passes on the whole repository.
- CI is green on GitHub.
- Every cross-reference in the new documents points to an existing file or section.

**What I need from you.** Answers already given at the start of the step (repository location, GitHub, step count, UI direction, pace).

**Risks.** Low. The main risk is inconsistency between the copied specs and the new documents; the review checks it.

**Review and adapt.** *(filled at step close, 2026-10-11)*
- *Is the sixteen-step order right, now that it is written out?* Yes. Steps 1 to 4 need only the laptop and phone. Step 4 is the largest; if it runs long, its device tests (S4.8) may finish alongside Step 5, because Step 6 needs only the G1 capture-path decision.
- *Is anything missing from the document set?* No. The copied specs keep A5000-specific details where that machine is the candidate; Step 5 updates them for the confirmed machine.
- Result: Step 0 closed, report D-0030. No change to later steps.

---

## Step 1: Core foundations and shared contracts

| | |
|---|---|
| **Machine** | Laptop (no GPU, no phone) |
| **Depends on** | Step 0 |
| **Spec tasks** | Parts of P0.4 (monorepo scaffold, CI) |
| **Rough size** | 1 to 2 weeks |

**Goal.** Build the shared base that every later step stands on: frame math in both languages, configuration, data schemas, the calibration toolkit, and a synthetic test building.

**Why now.** These pieces have no hardware dependency, and getting them right early prevents the most expensive class of bugs (wrong frames, wrong timestamps, mismatched payloads, uncalibrated numbers).

**Sub-tasks.**
- **S1.1 Python workspace.** `server/` as a uv workspace on Python 3.12 with ruff and pytest; package `beliefnav_core`. Data root and model cache read from `$BELIEFNAV_DATA` and `$HF_HOME`.
- **S1.2 Frames (Python).** SE(3) helpers, the camera flip `F`, the single-fix alignment `T_{M<-A}` (`docs/07 §1`), 4-DoF extraction (yaw and translation), tilt measurement for the gravity gate. A generator that writes **golden fixtures** (`fixtures/frames/*.json`): random and hand-picked poses, round trips, flips, gravity preservation, known answers.
- **S1.3 Kotlin JVM build.** Gradle (wrapper pinned) for the pure modules under `apps/android/`, starting with `core-frames`; JUnit 6 (Jupiter API). The Kotlin frame code passes **the same** golden fixtures. Builds use the JDK bundled with Android Studio (JBR 25.0.3), set for Gradle in `~/.gradle/gradle.properties` because the shell's `JAVA_HOME` points at JDK 27-ea (D-0033).
- **S1.4 Clock conversion.** A `ClockMap` in Kotlin that converts `elapsedRealtimeNanos` sensor times into the ARCore time base from logged clock pairs, with tests on synthetic drifting clocks.
- **S1.5 Configuration.** One config object per component with defaults from `docs/07`, a stable hash of every config, load and save as JSON, and the rule that experiments log the full config. Same defaults mirrored in Kotlin data classes; a test checks both sides agree.
- **S1.6 Schemas.** Pydantic models for the online API (`LocalizeRequest/Response`, `NeedRequest/Response`, `VerifyRequest/Response`), the belief summary, the navigation graph, place-graph nodes, text anchors, view signatures, map and bundle manifests, and **event-log events** (`ARCHITECTURE.md §7.4`). JSON Schemas exported to `schemas/`. Kotlin serialization models with contract tests on shared example payloads.
- **S1.7 Calibration toolkit.** Logistic and isotonic calibrators, temperature scaling, ECE and reliability diagrams, NEES, Wilson and bootstrap intervals, the PAC conformal quantile, Learn-then-Test with fixed-sequence and Bonferroni control. Tests on simulated data with known answers.
- **S1.8 Synthetic mini-building v0.** A generator in `server/sim` and a small committed fixture: two floors with identical corridors, room numbers that differ only in the floor digit, text anchors with legibility, a navigation graph with stairs and a lift, a few points of interest with opening hours, and synthetic view signatures.
- **S1.9 CI.** GitHub Actions runs the style check, `pytest` and the Gradle JVM tests on every push.

**Outcome.** `beliefnav_core`, `core-frames`, `schemas/`, `fixtures/`, a working CI.

**Done when.**
- Golden frame tests pass in Python and Kotlin on the same files.
- Every schema round-trips (Python to JSON to Kotlin and back) on the example payloads.
- Calibration toolkit tests pass (for example, isotonic calibration on a known miscalibrated simulator reduces ECE below a set bound; the PAC quantile meets its coverage in repeated draws).
- CI is green.

**What I need from you.** Nothing; the JDK question is settled (D-0033).

**Risks and fallbacks.**
- Gradle and the Kotlin daemon are heavy on 12 GB of RAM. Fallback: cap Gradle memory in `gradle.properties`, disable the daemon in CI, watch `sysmon.sh`.

**Review and adapt.** *(filled at step close, 2026-10-11)*
- *Are the schemas complete enough for Steps 2 and 3?* Yes for a first version: a full event log and a whole building could be written with them. Writing them exposed six gaps in `docs/06 §2`, fixed in the spec (D-0038). Steps 2 and 3 may add fields under the versioning rules.
- *Is the laptop comfortable for Kotlin builds?* Yes. One capped Gradle daemon with in-process Kotlin; free RAM never dropped below 5.6 GB; an incremental `check` takes under 10 s. Android Studio was installed before the step (D-0033) but was not needed open.
- The team gave the real building facts at close (PJ block, ISE on the 5th floor, D-0042), so S2.1 now simulates a PJ-block-like building and both look-alike cases.
- Result: Step 1 closed, report D-0043.

---

## Step 2: Localization belief engine in simulation (C1, C2, C3)

| | |
|---|---|
| **Machine** | Laptop |
| **Depends on** | Step 1 |
| **Spec tasks** | Simulation parts of P4.2, P4.3, P5.3, P5.5, P6.2, P6.3 |
| **Claims** | C1, C2, C3 |
| **Rough size** | 2 to 3 weeks |

**Goal.** Implement the phone-side brain of BeliefNav (alignment filter, multi-floor belief, evidence models, routing, prompts, robust prefixes, decision layer) as pure Kotlin modules, and evaluate it on simulated look-alike buildings before any building data exists.

**Why now.** These algorithms carry three of the five contributions. Building and testing them in simulation first means that when real data arrives, we are debugging the data, not the math. The same code will run on the phone unchanged (D-0023).

**Sub-tasks.**
- **S2.1 Simulator and event logs.** In `server/sim`: an agent walking a synthetic building of two to four look-alike floors, modelled on the PJ block (floors 4 to 6, CR x01 to x10, LAB 1 to 5, named cabins; worst and milder look-alike cases, D-0042); an ARCore drift model (per metre, worse on stairs, resets in lifts); a server-fix generator that produces correct fixes and other-floor confusers with realistic feature vectors; OCR reads with distance and angle legibility and digit confusion; throttled Wi-Fi scans; stair and lift events; tracking losses. Output: event logs in the shared format.
- **S2.2 Alignment filter (`belief`).** 4-DoF EKF, process noise growing with distance, gravity and Mahalanobis gates, anchor-relative re-expression, rate-limited render transform with the "re-aligning" signal.
- **S2.3 Multi-hypothesis belief (`belief`).** Association, weight update with `p_D`, spawn, prune, merge; text, Wi-Fi, motion and map-matching evidence; log-linear fusion; integrity state; commitment rule with a configurable `tau_commit`.
- **S2.4 Routing (`routing`).** Navigation-graph model, line-graph A* with turn, floor-change, accessibility and reliability costs; off-route detection with hysteresis; named-destination search; common-prefix extraction and the information-seeking prefix.
- **S2.5 Prompts (`active`).** View signatures, the observation model, information gain per second of effort, the 0.1-bit fallback rule; an effort model with a wheelchair variant.
- **S2.6 Decision layer (`decision`).** The ordered policy table and the guidance state machine (`ARCHITECTURE.md §10`).
- **S2.7 Replay runner (`replay`).** Reads an event log, drives the modules exactly as the app will, writes the belief and decision trace.
- **S2.8 Evaluation on simulation.** Python scripts in `server/eval`: integrity versus availability curves, time to correct commit, every cue ablation, Learn-then-Test certification of `tau_commit` on simulated held-out sessions, prompts versus passive versus random, prefix availability. Each run registered in `EXPERIMENTS.md`.
- **S2.9 Tests.** All unit tests listed in `docs/06 §10` for these modules, plus replay regression tests on small committed logs.

**Outcome.** Engine modules with tests, the replay runner, the simulator and a first evidence report.

**Done when.**
- Unit and replay tests pass in CI.
- On simulated look-alike floors, the certified commit rule keeps wrong-floor commits at or below 1 percent while reporting availability, and beats "trust the best fix" by a wide margin.
- Information-gain prompts reduce time to correct commit against passive and random prompts in simulation.
- The DP and A* tests match brute force on small cases.

**What I need from you.** Nothing beyond review of the results.

**Risks and fallbacks.**
- Simulation can flatter the method. Mitigation: the simulator uses pessimistic error models (digit confusion, correlated cues, missing fixes) and every assumption is listed in the report, to be checked against field data in Steps 6 and 11.

**Review and adapt.** *(filled at step close, 2026-10-11)*
- *Most sensitive parameters:* fix covariance inflation, share and spread of other-floor confusers, `p_correct` calibration, `p_D` from localizability, the OCR floor-digit confusion rate, Wi-Fi floor attenuation. Steps 6, 9 and 11 measure these first.
- *Decision layer and UI:* everything it decides is a field of the `decision` event; Step 4 can show all of it.
- Results (D-0051): integrity met by a wide margin (0.26% misleading at 75% availability against 29% for the best fix); certification of tau not yet achieved (conservative per-session bound); prompts not better than random or passive in this plate-rich corridor, and more exposed to floor-digit misreads.
- Rerun on the double-loop floors (D-0063): 0.14% misleading at 66% availability against 26% for the best fix; tau 0.99 certified; prompts still not better than passive.
- Plan changes: Step 11 adds a sparse-sign prompt test and a misread-robust text rule (fitted beta_text or two reads for floor-deciding plates) before claiming C2, and a tick-level certification with a dependence-aware bound.
- Audit of Steps 0 to 4 (D-0074): the fused floor posterior is calibrated in simulation (top-label ECE 0.020 at T = 1, E-02-07); two engine edge cases outside the simulator's reach were fixed (a lift ride without tracking loss, a new destination after arriving).

---

## Step 3: Need engine in simulation (C4)

| | |
|---|---|
| **Machine** | Laptop (CPU only) |
| **Depends on** | Step 1 |
| **Spec tasks** | Simulation parts of P7.3, P7.4, P7.5 |
| **Claims** | C4 |
| **Rough size** | 2 weeks |

**Goal.** Implement the server-side need pipeline (understand, retrieve, score, calibrate, build conformal sets, plan the visiting order, verify, certify the loop) with a pluggable model backend, and evaluate it on a synthetic place graph.

**Why now.** It needs no building and no GPU: small open models run on the laptop CPU for development, and the same interface will call the large model on the server later.

**Sub-tasks.**
- **S3.1 Synthetic need world.** A synthetic place graph (from the Step 1 building, extended with more places and objects), need classes (basic, academic and admin, medical and safety, comfort, named place), affordances, opening hours and timetables, and a generator of synthetic needs with their satisfying places and context times. Clearly marked as synthetic; real needs come from the formative study (Step 6) and NeedQA (Step 13).
- **S3.2 Model backend interface.** Two operations: expand a need into affordances, and score "can this place satisfy the need now?" as a probability of "Yes" from log-probabilities. Backends: a deterministic stub for tests, and a small open model on CPU for development. The server backend (vLLM) plugs into the same interface in Step 5. Prompt templates are versioned files.
- **S3.3 Retrieval.** A small embedding model on CPU for development, top-40 retrieval over node texts, and mandatory recall of named entities.
- **S3.4 Calibration and conformal sets.** The score calibrator, Mondrian split conformal with the PAC quantile, the clarifying question when the set is too large, the help-desk fallback when it is empty.
- **S3.5 Cost-aware sets.** The `lambda` family, threshold per `lambda` on one split, selection by expected walking on another.
- **S3.6 Availability.** Hours and timetables at the context time, default priors, and a decaying cache of verification outcomes.
- **S3.7 Visiting order.** The exact dynamic program and the greedy baselines; brute-force check up to 8 candidates.
- **S3.8 Verification update.** Bayes update with a verifier confusion matrix, replanning on failure, the one-tap override.
- **S3.9 Certified loop.** Learn-then-Test over the conformal parameters and the verifier threshold by replaying calibration needs.
- **S3.10 API.** FastAPI endpoints `/v1/need` and `/v1/verify` running on the stub backend, OpenAPI exported to `schemas/`, contract tests.
- **S3.11 Evaluation on simulation.** Coverage per class at alpha 0.05, 0.1 and 0.2, set sizes, clarification rate, walking at equal coverage against size-minimal sets, bad-outcome rate against the certified level.

**Outcome.** The need service (stub and CPU backends), its API, and a simulation report.

**Done when.**
- Coverage per class lies within the `NFR-COV-01` band on synthetic test needs.
- The DP equals brute force for every case up to 8 candidates.
- Certified settings hold on fresh simulated needs.
- API contract tests pass.

**What I need from you.** Nothing. Optionally, ten to twenty real need phrasings from the team to sanity-check the prompt templates.

**Risks and fallbacks.**
- Small CPU models score poorly. That is acceptable here: this step checks the machinery, not the final quality. The model choice is made on the server in Step 5.

**Review and adapt.** *(filled at step close)*
- What does NeedQA need to contain for calibration to be stable (counts per class)? At least 300 satisfiable calibration needs per class after the split, and above all many writers and phrasings: with 8 templates per intent, coverage under a phrasing shift varied with sd up to 0.26 and certification failed (E-03-01, E-03-04).
- Which prompt template version goes to the server? `score-v1` and `expand-v1` as the starting point, calibrated afresh with the server model in Step 5.
- Result: coverage in band for 11 of 12 cells with exchangeable needs (medical over-covers at alpha 0.1), the DP equals brute force, certified settings held on fresh needs, API contract tests pass; cost-aware sets walk 12 to 14% less. Report D-0058; plan change D-0059 (S5.4, S13.2, S13.4).
- Rerun on the double-loop floors (D-0063): coverage in band for 11 of 12 cells again, certified settings held, cost-aware sets walk 16.6% less but ask more questions; a calibration bug (retrieval misses) fixed.

---

## Step 4: Android app foundation, design system and capture mode

| | |
|---|---|
| **Machine** | Laptop + Galaxy A56 (USB) |
| **Depends on** | Steps 1 and 2 (engine modules), `UX.md` |
| **Spec tasks** | P0.5, P1.1 |
| **Gate** | G1 (device capability), except T5 (needs the server) and T6 (needs a second phone) |
| **Rough size** | 3 weeks |

**Goal.** A real app on the phone: the complete design system and every screen working on mock data (including the accessibility modes), an ARCore session with the device capability report, and a capture mode that can record mapping sessions.

**Why now.** The phone's limits (camera streams, clocks, heat) decide several later choices, so they must be measured before mapping starts. And building the UI against the simulated engine lets the team review the user experience long before the building is mapped.

**Sub-tasks.**
- **S4.1 Tooling.** Android Studio is already installed (D-0033); run its first-run wizard to install the Android SDK and accept the SDK licences (the team does this step), set Gradle memory limits for 12 GB of RAM, connect the A56 over USB with developer options. The phone is the 8 GB RAM, 256 GB storage variant.
- **S4.2 App skeleton.** Gradle multi-module app on the Step 1 build, Jetpack Compose with Material 3, brand tokens from `UX.md` (light, dark and high-contrast themes), typography scale, every user-facing string in resources, navigation and settings storage.
- **S4.3 Screens on mock data.** Onboarding (how you get around, vision preferences, permissions explained), home (need by text or voice, named search), candidates and plan, guidance in every state of `ARCHITECTURE.md §10`, arrival and verification, settings, about. A fake server plus a scripted scenario from the Step 2 simulator drive the real engine modules, so the full flow can be demonstrated on the phone without a map.
- **S4.4 Accessibility.** TalkBack labels and focus order, live announcements, 200 percent font scale, high-contrast theme, text-to-speech with short sounds and haptic patterns, step-free routing switch, Accessibility Scanner pass.
- **S4.5 ARCore session (P0.5).** Session with a pose and tracking HUD, camera-config enumeration, the JSON capability report (CPU image sizes and rates, depth support).
- **S4.6 Capture paths (T2).** Frame ring buffer (poses, intrinsics, timestamps only), VGA JPEG encode, asynchronous OES to FBO to PBO readback at 1080p or more with texture intrinsics.
- **S4.7 Capture mode (P1.1).** Recording API with a custom pose track (or readback frames as fallback), IMU at 200 Hz, Wi-Fi scans, depth, operator taps (floor, stairs, lift door, entrance, point of interest), clock pairs; a session folder and an on-phone summary.
- **S4.8 Device tests.** T1 thermal soak, T2 capture paths, T3 OCR read-rate versus distance, T4 clocks, T7 phone-down, T8 transitions (recording only), T9 Recording API, T10 profiling. Results go into `EXPERIMENTS.md`.
- **S4.9 Study-mode stub.** Consent screen, participant ID and condition lock, wired to the event log (completed in Step 14).

**Outcome.** An installable app with the full UI on mock data, the capability report, a working capture mode and the G1 test results.

**Done when.**
- The app installs and runs on the A56; every screen and state can be shown on mock data in light, dark and high-contrast themes.
- TalkBack can complete the main flow; Accessibility Scanner reports no errors.
- A 30-minute capture session records without drops, with monotonic timestamps and a clock residual under 5 ms.
- T1 to T4 and T7 to T10 pass, or their fallback is recorded as a decision.

**What I need from you.**
- The phone with USB debugging on, and the Android SDK installed through the Android Studio wizard.
- A corridor with door plates for T1 and T3 (about one hour of walking).
- Feedback on the screens from all four team members.

**Risks and fallbacks.**
- The A56 may give only VGA CPU images or a VGA recording. Fallback: readback frames at 2 to 3 fps for mapping (`docs/17 H10`).
- Heat in the 30-minute soak. Fallback: the thermal-adaptive policy, re-test.

**Review and adapt.** *(filled at step close, D-0073)*
- G1 result so far: mapping uses the ARCore recording path, a 1920x1080 H.264 video at 30 fps with our pose track intact (T9, E-04-04), with JPEG frames from the 1080p CPU image as the fallback. Routine queries are sent at 640x360 (box-downscaled CPU image, T2) and high-resolution queries at 1600x900 (texture readback, T2). ARCore frame times use the boot clock, so sensor times need no conversion on the A56 (T4, D-0071). Heat is the open risk: SEVERE after 3 minutes on a warm, charging phone (E-04-05). T1, T3, T7, T8, the 30-minute capture and a TalkBack walk-through run at the next college visit, before Step 6 (D-0072).
- What did the team change in the UI after using it? Nothing: the four team members reviewed the screens and approved them. The 200% font checks changed the guidance prompt, the About and Developer scrolling and the logo before the review.
- Result: Done, with the A56 field tests carried (D-0072, report D-0073).

---

## Step 5: GPU server setup

| | |
|---|---|
| **Machine** | **The college GPU workstation** (RTX PRO 4500 Blackwell 32 GB, Ubuntu 24.04 on WSL2; D-0077) |
| **Depends on** | Steps 1 and 3 |
| **Spec tasks** | P0.1, P0.2, P0.3, P0.4 |
| **Gate** | G1 test T5 (connectivity) |
| **Rough size** | 1 to 2 weeks |

**Goal.** A working, documented, repeatable server: drivers, Python stack, vision libraries, the shared vision-language model, the API online, health checks and a measured network path.

**Why now.** Everything from Step 6 on needs it. This is the step where the team gives the machine details.

**Sub-tasks.**
- **S5.1 Machine facts.** Record the confirmed machine (OS, GPU, RAM, disk, access, owner rules) in `CLAUDE.md` and `DECISIONS.md`; compare against `SERVER_REQUIREMENTS.md`.
- **S5.2 Setup skill.** Write `.claude/skills/setup-server/` for this machine (WSL2 variant, D-0080) and run it: the Windows side (`.wslconfig`, Ubuntu from the official WSL image, since `wsl --install` cannot fetch its list through the college filter), the bootstrap of Claude Code on the server (D-0078) with GitHub access (D-0079), driver check, uv, Python 3.12, PyTorch wheels for Blackwell, `$BELIEFNAV_DATA` folders, model cache.
- **S5.3 Vision stack (P0.2).** pycolmap 4.x, hloc, LightGlue, ALIKED, MegaLoc, PoseLib, docTR; run the feasibility checks on the GPU.
- **S5.4 Vision-language model (P0.3).** Choose and pin a Qwen-VL-class 7 to 8B checkpoint, comparing its 4-bit and FP8 versions (D-0080); serve it with vLLM capped by `--gpu-memory-utilization`; check log-probs, an image question, the 40-prompt scoring latency and peak VRAM; run the D-0016 check against a same-size text model; plug it into the Step 3 backend interface and calibrate it afresh with the `score-v1` and `expand-v1` templates (D-0059).
- **S5.5 API online.** FastAPI with TLS, `/healthz`, `/v1/need` and `/v1/verify` on the real model, systemd user services, the WSL keep-alive task; bound to the network path of D-0081 once it is chosen.
- **S5.6 Network (P0.4).** Settle the path with the guide's answer (D-0081) and test it on campus; the phone reaches `/healthz`; T5 connectivity map from the PJ block (p50 at most 80 ms); laptop to server upload rate; update the documents that still name Tailscale.
- **S5.7 Health check.** `.claude/skills/server-health/` (read-only): GPU, disk, services, versions, network path, certificates. `tools/sysmon.sh` on the server.
- **S5.8 Versions.** Every installed version and model hash in `versions.md`.
- **S5.9 API keys (D-0089).** An `X-API-Key` header on every route except `/healthz`; keys stored hashed on the server, outside git; a command-line tool to issue and revoke a key per device; tests for a missing, a wrong and a revoked key. Done before any inbound rule for port 8443.

**Outcome.** A running server reachable from the phone, with setup and health skills.

**Done when.** The P0.1 to P0.4 acceptance tests pass, the phone gets `/healthz` over the chosen network path, T5 numbers are recorded, and a fresh shell can rebuild the environment from the skill.

**What I need from you.**
- Machine access (SSH or remote desktop) and admin rights, or someone who has them.
- The owner's rules (uptime, shared use, disk).
- The guide's answer on the network path (D-0081), and a campus visit or a teammate on campus for the network test.
- A Claude Code sign-in and a fine-grained GitHub token on the server (D-0078, D-0079).
- A Hugging Face token only if the chosen model is gated.

**Risks and fallbacks.**
- Not enough disk (at least 300 GB free needed before scanning). Fallback: process one floor at a time, keep only two map versions.
- Campus Wi-Fi cannot reach the server. Fallback: a rule from college IT for one port, a tunnel with permission, or a rented GPU on live days (D-0081).
- A library has no Blackwell build. Fallback: a newer version, a build for architecture 120, or a pure-PyTorch component (D-0080).

**Review and adapt.** *(filled at step close, D-0091)*
- Does the model and memory budget leave room for mapping and serving as planned? Yes. The resident Qwen3-VL-8B FP8 model holds 15.5 of 32 GB (cap 0.45), and the vision checks ran beside it (P0.2 re-run at close). Mapping runs still stop the online services. On this machine vLLM needs two kernel switches and an image cap (D-0085).
- Does the network meet the latency budget from the building? Not known yet. A Cloudflare quick tunnel works but adds 300 to 500 ms per request (E-05-06), far above the p50 budget of 80 ms; the direct campus Wi-Fi test runs at the next visit (D-0090).
- What changed in the plan: S5.9, per-device API keys before any inbound connection (D-0089); the network test becomes a Step 6 precondition (D-0090); the need calibrator fix comes forward from Step 12 (D-0087), because a confident 8B model breaks the Step 3 feature design.
- Result: Done, with the network test carried (D-0090, report D-0091).

---

## Step 6: First scans, decisive experiment and formative study

| | |
|---|---|
| **Machine** | Phone + server + laptop |
| **Depends on** | Steps 4 and 5, the Step 4 field tests on the A56: T1, T3, T7, T8, a 30-minute capture and a TalkBack walk-through (D-0072), and the Step 5 network test: the phone reaches the server over the chosen path, T5 and the upload rate (D-0090). The scans of S6.2 and S6.3 may run on the same visit as these tests, once the floor 5 pilot passes the validator on site (D-0099) |
| **Spec tasks** | P1.2, P1.3, P1.4, P1.5 |
| **Gate** | G2 (aliasing severity); G4 for the formative study |
| **Rough size** | 2 to 3 weeks (the formative study runs in parallel) |

**Goal.** Learn how the real building behaves: validate the scan protocol, and measure how often a standard pipeline puts people on the wrong floor. Start collecting real needs.

**Why now.** The wrong-floor rate decides how strongly the paper leads with C1 (`docs/16 §5`). It must be known before the heavy research work.

**Sub-tasks.**
- **S6.1 Session validator (P1.2).** Built in Step 7 as S7.0 (D-0095); Step 6 runs it on every scan session.
- **S6.2 Pilot scan (P1.3).** One floor, S1 and S2; update the protocol from what went wrong. Test a seated-height pass on one corridor for the wheelchair mode.
- **S6.3 Two look-alike floors.** Floors 5 and 6 (D-0099). Scan with bridges and lift lobbies.
- **S6.4 Decisive experiment (P1.4).** Plain hloc maps per floor; localize queries from both floors against the joint map; wrong-floor rate and confidently-wrong rate with and without the gravity check and the doppelganger check. Validate the server stack on InLoc against published numbers. Measure A56 ARCore drift per 100 m and across a lift ride.
- **S6.5 Gate G2.** Apply the decision rule and record it in `DECISIONS.md`; update `STEPS.md` if the claim weight shifts.
- **S6.6 Formative study (P1.5).** Claude prepares the survey forms, observation sheets and analysis scripts from `docs/15`; the team runs the survey, observations, interviews and signage audit. At least 300 need phrasings feed Step 3's calibration and the NeedQA design.

**Outcome.** Validated sessions, an updated protocol, the G2 table (it goes into the paper's introduction), drift numbers and a formative-study report.

**Done when.** The P1.2 to P1.5 acceptance tests in `docs/10` pass and G2 is decided.

**What I need from you.** Building access on scan days, two people per scan, survey distribution, interview scheduling.

**Risks and fallbacks.** G2 below 3 percent: add a second look-alike block or wing, add public multi-floor data, shift weight to C2 to C4.

**Review and adapt.** *(filled at step close)*
- G2 outcome and its effect on Steps 9, 11 and 13: 9.3% wrong floor (CI 4.7 to 15.1%), in the 3 to 10% band, so C1 is broadened to integrity in general (D-0109). Wrong place on the right floor (32.2%) is the larger effect in the PJ block. Steps 11 (S11.5) and 13 (S13.5) report wrong floor and wrong place separately; Step 9 is unchanged. The belief engine already cuts misleading output from 41.5% to 4.1% with no wrong floor (E-06-06).
- Does the seated-height pass help? Not tested: the team dropped it on the campus day (D-0102). It stays out of the standard protocol; wheelchair mode is outside the MVP and shown in the app as coming soon (D-0112).
- Other findings for later steps: plain SfM collapses a PJ floor (E-06-03), so Step 7 builds floor maps from ARCore poses (D-0107) and adds three rework items (E-06-02); the inlier count beats a learned look-alike check (E-06-07), so `p_correct` stays inlier-based.
- Carried (D-0110): the G1 field tests to Step 10's first live walk; the formative study runs when the team can, with a fallback for S12.3.
- Result: Step 6 closed on 2026-10-16, report D-0111.

---

## Step 7: Offline mapping pipeline

| | |
|---|---|
| **Machine** | Server (laptop for review) |
| **Depends on** | Step 6 for S7.9, S7.10 and G3; S7.0 to S7.8 start early on public, home and corridor data (D-0093) |
| **Spec tasks** | P1.2 (validator), P2.1 to P2.6, P5.1, P5.2, P6.1 (localizability v0) |
| **Gate** | G3 (map quality) |
| **Rough size** | 3 to 4 weeks |

**Goal.** The `beliefnav-map` pipeline that turns sessions into a complete, versioned, quality-checked map, for any number of buildings chosen by `building_id` (`PRODUCT.md` §9); the MVP map covers two floors of the PJ block (D-0097).

**Sub-tasks.**
- **S7.0 Session validator (P1.2, moved from S6.1, D-0095).** Frame drops, tracking-loss spans, blur histogram, floor-label coverage, and how far depth images lag their frames (`depth_t_ns`, D-0074), as an HTML report.
- **S7.1 CLI framework.** Resumable stages with cached outputs, config logging and a run report.
- **S7.2 Keyframes (P2.1).** Motion and sharpness selection.
- **S7.3 Features and gated pairs (P2.2).** MegaLoc and ALIKED features; sequential, prior-spatial and floor-gated retrieval pairs.
- **S7.4 Reconstruction (P2.3).** COLMAP 4.x with ARCore priors, components joined only through staircase bridges, Sim(3) and gravity alignment, the map frame definition.
- **S7.5 QA report (G3).** Registration, reprojection, floor height consistency, cross-floor contamination (must be zero), scale check.
- **S7.6 Text anchors (P2.4).** OCR, normalization, 3D lifting, clustering, classification, legibility.
- **S7.7 Navigation graph (P2.5).** Walkable mask, skeleton, graph, attachments, stairs and lift edges, widths and accessibility flags.
- **S7.8 Map store and bundle (P2.6).** Server store and client bundles for many buildings, each chosen by `building_id` and versioned (`PRODUCT.md` §9; option A downloads a bundle by location code); client bundle at most 25 MB, validator, content hashes.
- **S7.9 The two MVP floors (P5.1, P5.2; D-0097).** Scan the two chosen floors, the staircase bridges and lift lobbies between them (S1 and S2); two-floor build with contamination QA at zero.
- **S7.10 Localizability v0 (P6.1).** View signatures and empirical localizability from S2.
- **S7.11 POI proposals v0 (optional, an early part of S12.1, D-0119).** OWLv2 on the keyframes with a building vocabulary, lifted and clustered like the text anchors, written as proposals with a review page; recall against the scan-time POI taps. Nothing enters the graph or the bundle until approved in Map Studio (S8.5).

**Outcome.** A draft map version of the two MVP floors with QA, in a store that serves many buildings.

**Done when.** G3 passes on both MVP floors, the bundle is within budget and hashes verify, and the store serves a building chosen by `building_id`.

**What I need from you.** A scan day for the two MVP floors if Step 6 did not already cover them; two tape-measured distances per floor for the scale check.

**Risks and fallbacks.** Fragmented corridors: extra coverage passes, fixed-pose triangulation, line features, re-scan (`docs/12 R2`).

**Review and adapt.** *(filled at step close, 2026-10-16)*
- Which corridors are weak, and does the localizability map confirm it? Not yet: localizability v0 is calibrated (ECE 0.036) but sits near the overall rate everywhere (92.8% of 152 biased trials succeed), so it cannot rank corridors (E-07-09). The weak places found are structural instead: look-alike staircases and lift lobbies, which joined wrongly with 500 to 670 inliers (E-07-04), and the half-turn symmetry of the floor.
- The map: `bmsce_pj_v1-11ea271f`, floor 5 complete, floor 6 S1 segment 2 only (its ARCore track broke, D-0126, D-0127). G3 passes on registration, gravity, contamination and floor-to-floor height; reprojection (1.53 px), floor heights (98% within 0.5 m) and floor 6 scale and extent miss; absolute scale is open (E-07-05). P2.4 reads 6 of 21 floor 5 plates (E-07-06). The misses are carried; the team goes on with v1 and rescans after the build (D-0128).
- Changes to later steps (D-0130): S8.5 enters rooms from the plan where no plate was read; Step 9 evaluates floor 6 on segment 2's area only; Step 11 uses localizability v0 as a near-constant until the v2 rebuild.
- Result: Step 7 closed on 2026-10-16, report D-0129.

---

## Step 8: Map Studio

| | |
|---|---|
| **Machine** | Laptop (web development) + server (Studio API) |
| **Depends on** | Step 7 |
| **Spec tasks** | P2.5 (verifier tool), base of P7.2 |
| **Rough size** | 2 to 3 weeks |

**Goal.** The web app where a person reviews, corrects, completes and publishes a map (`ARCHITECTURE.md §4.3`).

**Sub-tasks.**
- **S8.1 Studio API.** Versions, navigation graph, places, knowledge, QA endpoints; accounts and roles; drafts and publishing.
- **S8.2 Web app scaffold.** Vite, React and TypeScript; design tokens shared with the app; layout for a laptop screen; keyboard shortcuts for fast review.
- **S8.3 Views.** 3D point cloud and cameras per floor; 2D floor raster; graph and text anchors on top.
- **S8.4 Graph editor.** Nodes and edges, door states, one-way, stairs, lifts, ramps, widths, accessibility.
- **S8.5 Places review.** Accept, reject, merge and edit rooms and points of interest with best-view crops. It also shows the S7.11 POI proposals (`pois.json`), which enter the place graph only when accepted (D-0119); rooms whose plates were not read (15 of 21 on floor 5, E-07-06) are entered from the fire-escape plan with their doors on the graph (D-0130).
- **S8.6 Knowledge.** Hours, services, access, priors, timetable CSV import; saved without rebuilding the visual map.
- **S8.7 Publish.** Diff, publish (new bundle and hash), roll back.
- **S8.8 Usability check.** One floor fully reviewed by a teammate, timed.

**Outcome.** Map Studio v1 and the first published map version.

**Done when.** One floor is verified and published through Map Studio, the server serves it, and the app downloads its bundle. The operator fixes at most 10 graph edges per floor (P2.5). Off campus the app's download is tested with the Kotlin client against the live API; the phone itself downloads on the next college day (D-0132).

**What I need from you.** One teammate for the timed review; any building knowledge (hours, timetables) you can collect.

**Review and adapt.** *(filled at step close)*
- Is review time per floor close to the 1 to 2 hour target? What slowed it down?
- Result: the reviewer's pass took 16.5 minutes for 288 proposals on floors 5 and 6, inside the target, because the rooms had been prepared from the plates first. The data slowed the work down, not the tool: unread plates, rooms copied from a plan that does not match the building, tapped places at the operator's position, and a map view that was hard to click. Plates are now read by the vision-language model and tapped places sit on their objects (D-0137 to D-0140). Map v2 was published by the reviewer, v3 adds faculty details. Report D-0141; plan change D-0142.

---

## Step 9: Localization service and evaluation harness

| | |
|---|---|
| **Machine** | Server |
| **Depends on** | Steps 7 and 8 |
| **Spec tasks** | P3.1 to P3.6 |
| **Claims** | Foundation for C1 |
| **Rough size** | 2 to 3 weeks |

**Goal.** The production `/v1/localize` endpoint with calibrated multi-floor hypotheses, and a one-command evaluation harness. Floor 5 is the evaluation floor; floor 6 stays as mapped for the stairs demonstration (D-0146).

**Sub-tasks.**
- **S9.1 Endpoint (P3.1).** Retrieval, place clustering that keeps every floor's best cluster, LightGlue, gravity-checked PnP, covariance, features, priority queue and coalescing; p50 at most 150 ms server-side.
- **S9.2 Pseudo ground truth (P3.2).** Joint SfM of S1 and S2 with S2 excluded from the map; uncertainty estimate.
- **S9.3 Harness (P3.3).** Recall at thresholds with the correct floor, wrong-floor rate, latency; one command, one report. Also recall with and without the stray-point filter, and the floor height against the floor points (D-0142).
- **S9.4 Model benchmark (P3.4).** MegaLoc versus SALAD versus BoQ, ALIKED versus SuperPoint, on S2 and a public subset; decision recorded with numbers.
- **S9.5 Fix calibrator (P3.5).** `p_correct` calibrator and covariance inflation; ECE reported; NEES near 4.
- **S9.6 Latency study (P3.6).** Campus Wi-Fi on every mapped floor (D-0081); p50 and p95. Carried to a college day (D-0143).
- **S9.7 Fallbacks.** RoMa v2 dense fallback with stored depth; doppelganger score as a feature.

**Outcome.** A calibrated localization service and the evaluation harness.

**Done when.** The P3.1 to P3.6 acceptance tests pass.

**Review and adapt.** Report D-0157.
- Are the calibrated hypotheses informative enough for the belief, or must the server return more features? Informative enough: on reference-truth frames the top hypothesis is right 98% of the time within 1 m, wrong floor 0%, and only 1 of 233 answered held-out queries was confidently wrong. No new features are needed. Two caveats go to the belief: `p_correct` was fitted on two walks only (the third walk of Step 10 is its first clean test), and fix errors are heavy-tailed (a covariance inflated to a mean NEES of 4 is wide for typical fixes), so one fix must never be decisive.
- Result: P3.1 to P3.5 pass (p50 108 ms, recall 93.8% within 0.25 m and 2 deg, ECE 0.025, NEES 4.00); P3.6 carried (D-0143). Plan changes: OCR fit to Step 10 (D-0153); fixes carry their calibrator and new maps are refitted (D-0158).

---

## Step 10: Android runtime MVP on one floor (milestone M1)

| | |
|---|---|
| **Machine** | Phone + server |
| **Depends on** | Steps 4, 8 and 9; before the first live walk, the carried G1 field tests (T1, T7, the T5 walk, the T8 loop, TalkBack) or their fallbacks (D-0110) |
| **Spec tasks** | P4.1 to P4.5 |
| **Rough size** | 3 weeks |

**Goal.** A visitor can be guided on one floor to a named destination with stable world-locked AR, in every accessibility mode.

**Sub-tasks.**
- **S10.1 Query path (P4.1).** Ring buffer, query scheduler with the schedule of `docs/06 §6.2` (every 1.5 s while not committed, with `DecisionConfig.routine_query_period_s` set to that interval, D-0075), network client with map-version pinning and offline queueing (HTTP 410 means the request was replaced, D-0152). The response carries the `p_correct` version and its base rate, which the belief uses for the fix odds; calibrators are refitted after any new mapping run before it goes live (D-0158). The app logs its on-device OCR readings with the query frames, and the replay runner fits `ocr_eps_read` and `ocr_eps_mis` against the map's text anchors and the reference truth (D-0153).
- **S10.2 Live alignment (P4.2).** The Step 2 EKF on real fixes; no visible jumps above 0.3 m per frame.
- **S10.3 Routing on the phone (P4.3).** Line-graph A*, off-route, named search from the bundle.
- **S10.4 Rendering (P4.4).** Ribbon, arrows, labels and minimap, drawn by the app's own OpenGL ES 3 renderer (D-0182); at least 30 fps.
- **S10.5 Glance mode.** Voice and haptic cues between decision points; phone-down tolerance (T7 re-run with live localization).
- **S10.6 Accessibility modes live.** Low-vision audio-first guidance, high-contrast AR. Step-free routing returns with wheelchair mode (D-0167).
- **S10.7 Registration measurement (P4.5).** AprilTag checkpoints, held by hand at marked spots (D-0166): a survey walk gives each tag's pose in M, a registration walk with the app gives the error; median and p90 at five tags.
- **S10.8 MVP demo.** Demo video; T5 re-run on device.

**Outcome.** Milestone M1.

**Done when.** The MVP gate in `docs/10` passes and `NFR-ACC-02` is measured.

**What I need from you.** Five printed AprilTags held at marked spots (D-0166); campus day 2026-10-24 for the G1 tests, the third floor 5 walk, the tag survey and P3.6 (D-0165); a second campus day for the live walks and the demo. Work is split between the server and the laptop (D-0164).

**Review and adapt.** *(filled at step close)*
- What did real walking reveal about glance mode, prompts and comfort?
- Result: *pending*

---

## Step 11: Multi-floor belief and active disambiguation, live (milestone M2)

| | |
|---|---|
| **Machine** | Phone + server |
| **Depends on** | Step 10 |
| **Spec tasks** | P5.3 to P5.6, P6.1 to P6.4 |
| **Claims** | C1, C2, C3 |
| **Rough size** | 3 to 4 weeks |

**Goal.** The full multi-floor belief with text, Wi-Fi and motion evidence, certified commitment, camera prompts and robust prefixes, running live in the building.

**Sub-tasks.**
- **S11.1 Mixture belief live (P5.3).** With `p_D` from the localizability map; scripted replay scenarios from real logs. The PJ block has two lifts per floor: the lift re-initialisation must start at the lift actually ridden, while `BuildingMap.liftNodes` keeps one lift per floor today (D-0076). Stacked look-alikes (D-0178): an answer that gates against a hypothesis shifted by whole storeys is a look-alike of that hypothesis, not unexplained; regression cases the E-10-02 stairs replay and the E-10-04 T7 lowered stop.
- **S11.2 Text evidence (P5.4).** ML Kit on device against anchors; read-rate versus distance curve on the A56.
- **S11.3 Wi-Fi and motion (P5.5).** Floor-change detection precision and recall on recorded rides and climbs.
- **S11.4 Calibration from field data.** Cue weights, fused-posterior recalibration (fitted on field sessions as in E-02-07 and applied on the phone in Kotlin, checked on shared fixtures, D-0076), OCR error rates, the confuser share and spread, `p_D` from localizability against a constant (D-0051; localizability v0 is a near-constant until the v2 rebuild, D-0130), `p_correct` refitted with the third walk and the field sessions, with per-walk reliability (D-0158), Learn-then-Test `tau_commit` on held-out sessions with a tick-level loss and a dependence-aware bound (per-session bounds certified only tau 0.999 in simulation).
- **S11.5 Integrity dashboard (P5.6).** Committed-wrong-floor and committed-wrong-place rates on the aliased-start protocol, including look-alike spots within a floor (G2, D-0109).
- **S11.6 Prompts (P6.2).** Information-gain prompts with visual and haptic cues; prompt latency under 100 ms.
- **S11.7 Robust prefixes (P6.3).** Common-prefix guidance and cue modes switched by the belief.
- **S11.8 Pilot (P6.4).** Passive versus random versus information-gain prompts, three to four people.
- **S11.9 Prompts where they should matter (D-0051).** Before claiming C2: a misread-robust rule for floor-deciding plates (fitted `beta_text` below 1, or two consistent reads), and the prompt comparison at aliased spots with sparse signs, where random turns rarely find text. Simulation showed no gain in the plate-rich ISE corridor.

**Outcome.** Milestone M2: the C1 to C3 system working in the building.

**Done when.** The P5.3 to P6.4 acceptance tests pass.

**What I need from you.** Pilot participants (three to four, can be team members' friends), lift and stair recordings.

**Review and adapt.** *(filled at step close)*
- Do field results match the simulation of Step 2? Where not, what changes?
- Result: *pending*

---

## Step 12: Need understanding, live (milestone M3)

| | |
|---|---|
| **Machine** | Phone + server |
| **Depends on** | Steps 3, 8 and 11 |
| **Spec tasks** | P7.1 to P7.5 |
| **Claims** | C4 |
| **Rough size** | 3 to 4 weeks |

**Goal.** "I need X" works end to end in the building: candidate sets with guarantees, a visiting order, checks on arrival and replanning.

**Sub-tasks.**
- **S12.1 Automatic place graph (P7.1).** Open-vocabulary detection, SAM 2 masks, 3D lifting, fusion, captions, suggested affordances. Starts from the vision plate reader and the staff details already in the place graph (D-0138, D-0140, D-0142).
- **S12.2 Map Studio v1 (P7.2).** Objects, knowledge and timetables review; floor verification within 2 hours.
- **S12.3 Need service on the real model (P7.3).** Expansion, retrieval, scoring, calibrator fitted on formative-study needs (at least 300), or, if the study has not run, on the synthetic set plus the team's phrasings with NeedQA as the real-needs test (D-0110); development-set AUROC.
- **S12.4 Sets and plans (P7.4).** Mondrian conformal sets, clarification, availability, DP, explanations; coverage within `NFR-COV-01` on the development split.
- **S12.5 Verification (P7.5).** Verification service, the app controller, Bayes update and replanning; sensitivity and specificity on labelled frames.
- **S12.6 Need UI live.** Candidate list, plan strip, clarifying chips, arrival screens, all accessibility modes.

**Outcome.** Milestone M3: the complete system.

**Done when.** The P7.1 to P7.5 acceptance tests pass.

**What I need from you.** About 300 labelled verification frames (open or closed, present or absent) collected in the building; opening hours and timetables.

**Review and adapt.** *(filled at step close)*
- Is the model's scoring good enough, or do we need the text-model fallback of D-0016?
- Result: *pending*

---

## Step 13: Full offline evaluation (reduced, D-0214)

| | |
|---|---|
| **Machine** | Server (the laptop for code that needs no data) |
| **Depends on** | Step 12 |
| **Spec tasks** | P8.3, offline experiments of `docs/09` §3 to §5 and §7 |
| **Claims** | The offline evidence for C1 to C4 (C5 is not pursued, D-0214) |
| **Rough size** | About 1 week |

**Goal.** Every offline experiment, with baselines and ablations, on the recordings already on the server, and one command that regenerates every table of the paper.

**Sub-tasks.** S13.4 to S13.6 are the step. S13.1 to S13.3 are not done (D-0214): they built the released datasets of claim C5 and stay as future work.
- **S13.1 Ground truth (not done, D-0214).** Total-station survey of control points and AprilTags; dense capture; reference reconstruction; query ground truth with its error distribution.
- **S13.2 NeedQA (P8.1; not done, D-0214).** 800 to 1,200 needs from scenario cards, two annotators each in Map Studio, adjudication, Krippendorff's alpha. About 2,400 card-based phrasings from at least 60 writers plus about 600 free-form needs with two annotators (D-0060), so every Mondrian class has at least 300 calibration needs; split by writer; report coverage under the writer split.
- **S13.3 BMSCE-MF packaging (P8.2; not done, D-0214).** Face and screen blurring, splits, loaders, datasheet.
- **S13.4 Baselines and ablations (P8.3).** Every table of `docs/09` generated from logs by the harness, including the clarification policy (ask above `K_max` against ask only when the expected walking saved exceeds the effort, D-0059).
- **S13.5 Integrity and calibration transfer.** Stanford-style diagrams, held-out floor tests; misleading rates split into wrong floor and wrong place (G2, D-0109).
- **S13.6 System costs.** Latency breakdown, bandwidth, battery, GPU load with 1, 4 and 8 clients, failure taxonomy.

**Outcome.** The full offline results for C1 to C4.

**Done when.** P8.3 passes (the tables are generated from logs) and every offline table regenerates from one command.

**What I need from you.** Server sessions. The battery cost comes from the T1 run (E-10-13: 80 to 72% in 32 minutes of guidance), with the radio's share checked on the campus visit.

**Review and adapt.** Filled at close (report D-0215, plan change D-0216).
- Which claims are strongly supported, which need softer wording (`docs/03 §4`)? C1 is strongly supported on wrong floor (no wrong-floor commitment in field replays; the multi-cue belief halves wrong-place commitment, 2.33% against 5.12%); its cue fusion rests on simulation until the visit's logs, and transfer to an unseen floor is a stated limit. C2 is not shown to save time in simulation: the paper words prompts as integrity-preserving (information-gain prompts mislead 0.07% against 0.34% for random) unless the pilot shows a time gain. C3 has simulation evidence only (E-02-06). C4 is weaker than planned: coverage 84.4% at alpha 0.1 is below NFR-COV-01 without a PJ refit, and the DP order does not beat best ratio on realized walks; both are reported as negative results.
- Result: P8.3 passes; one command regenerates every offline table (E-13-01 to E-13-07). Carried (D-0216): reruns with the final visit's logs before Steps 10 to 12 close, the floor 6 transfer after a floor 6 rescan, RQ1 rows on LaMAR CAB in the next server session.

---

## Step 14: Hardening, accessibility review and user study (milestone M4)

| | |
|---|---|
| **Machine** | All |
| **Depends on** | Step 13 |
| **Spec tasks** | P9.1 to P9.3, the modality comparison of `docs/09 §3.5` |
| **Rough size** | 4 to 5 weeks |

**Goal.** A robust system, reviewed with real users including low-vision and wheelchair users, and the main user study.

**Sub-tasks.**
- **S14.1 Hardening.** Thermal and battery behaviour, second device (T6), crash and edge-case fixes, offline behaviour.
- **S14.2 Accessibility review.** Sessions with low-vision users and users who avoid stairs (wheelchair users once that mode ships, D-0112); fixes; decision on shipping a Kannada interface (D-0021).
- **S14.3 Study mode complete.** Consent, conditions, logging, export.
- **S14.4 Approvals (P9.1).** Ethics and consent package, as arranged by the team.
- **S14.5 Pilot (P9.2).** Three to four participants; protocol frozen.
- **S14.6 Main study (P9.3).** N = 18 to 24 within-subjects, three conditions, plus the modality comparison.
- **S14.7 Analysis.** Mixed-effects models, questionnaires, thematic analysis, notebooks.

**Outcome.** Milestone M4: evidence ready for submission.

**Done when.** The P9 acceptance tests pass and the analysis notebook reproduces every reported number.

**What I need from you.** Recruitment, approvals, a second ARCore phone on study days, experimenters for each session.

**Review and adapt.** *(filled at step close)*
- What do participants' results and comments change in the paper's story?
- Result: *pending*

---

## Step 15: Paper, release and final handover

| | |
|---|---|
| **Machine** | Laptop |
| **Depends on** | Step 14 |
| **Spec tasks** | P10 |
| **Rough size** | 4 weeks |

**Goal.** The IMWUT submission, the released artifacts, the capstone deliverables, and a repository that someone else could pick up.

**Sub-tasks.**
- **S15.1 Paper.** IMWUT draft following `docs/13 §2`, figures generated from logs, claims checked against `docs/03 §4` with the wording of the Step 13 review (D-0215, D-0216), an AI-use disclosure that follows the ACM authorship policy.
- **S15.2 Licence review.** Check every dependency and model for the release (D-0027); swap anything that cannot ship.
- **S15.3 Artifact.** Code, models, configs and a reproducibility checklist.
- **S15.4 Dataset release.** BMSCE-MF and NeedQA, as permitted.
- **S15.5 Capstone deliverables.** Final report (in `report/`, at most 120 pages, started early on 2026-10-25, D-0218), demo video, presentation.
- **S15.6 Final handover.** `HANDOFF.md`, `DECISIONS.md` and every document brought to their final state.

**Outcome.** The submitted paper and the released project.

**Done when.** The paper is submitted, the artifact builds from a clean clone, and the capstone deliverables are accepted.

**Review and adapt.** *(filled at step close)*
- What would we do differently? (Recorded for the team and future students.)
- Result: *pending*
