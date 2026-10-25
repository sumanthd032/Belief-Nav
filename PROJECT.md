# BeliefNav: Project Guide

**Capstone title:** A Hybrid Vision-Based Indoor Localization and Intent-Aware Navigation Framework
**System name:** BeliefNav
**Institution:** BMS College of Engineering, Bangalore. Department of Information Science and Engineering. Course 23IS6PWPW1, batch 19.
**Team:** Sumantha, Suchand C Achar, Srajan Bhat, Vishwas Reddy. **Guide:** Dr. H. S. Guruprasad.
**Target venue:** none chosen; no paper is in the current plan (D-0219). `docs/13` keeps the venue analysis (IMWUT, ISMAR) for later.

> **In one sentence.** With nothing but a normal Android phone, BeliefNav takes a person from "I need X" to a place in the building that really provides X, while keeping track of where the person might be and which places might work, and it never shows a confident arrow when it could be wrong.

This guide explains the whole project in one place: the problem, the idea, every algorithm in plain words, the map, the contributions, the evaluation, the targets and the limits. It is written so that a new team member, an examiner or a reviewer can understand the project without reading anything else first. The formal details live in `docs/specs/` (cited as `docs/NN §x`), the system structure in `ARCHITECTURE.md`, and the order of work in `STEPS.md`.

---

## Contents

1. [The project in plain words](#1-the-project-in-plain-words)
2. [Who it is for](#2-who-it-is-for)
3. [The problem, stated precisely](#3-the-problem-stated-precisely)
4. [The core idea: two beliefs, and acting on them](#4-the-core-idea-two-beliefs-and-acting-on-them)
5. [How the system works end to end](#5-how-the-system-works-end-to-end)
6. [The algorithms, one by one](#6-the-algorithms-one-by-one)
7. [The map: what is built once per building](#7-the-map-what-is-built-once-per-building)
8. [What is new: the five contributions](#8-what-is-new-the-five-contributions)
9. [How we prove it works](#9-how-we-prove-it-works)
10. [Targets](#10-targets)
11. [Accessibility: one app for everyone](#11-accessibility-one-app-for-everyone)
12. [Hardware, software and cost](#12-hardware-software-and-cost)
13. [Limits and main risks](#13-limits-and-main-risks)
14. [Glossary](#14-glossary)
15. [Where to read next](#15-where-to-read-next)

---

## 1. The project in plain words

### 1.1 The situation
Picture a first-year student, or a parent visiting for the first time, inside a large college block. Every floor looks the same. The corridors have the same tiles, the same doors, the same notice boards. The visitor does not know room numbers. They know what they need: to print an assignment, to fill a water bottle, to find a quiet seat with a socket, to reach the department office before it closes.

### 1.2 Why current apps fail here
- **They need hardware on the walls.** Many indoor navigation systems depend on Bluetooth beacons or Wi-Fi infrastructure that was installed and surveyed for the purpose. Most buildings, including ours, have none.
- **They guess the floor, and they guess with confidence.** Camera-based systems compare what the phone sees with a stored map. When floor 2 and floor 3 look the same, the best match is often on the wrong floor, and the app still shows a precise arrow. The user follows it the wrong way.
- **They expect an exact destination.** You must type "Room 204". If you only say "I need to print", the app either does not understand, or it picks a single place without checking whether it is open.

### 1.3 What BeliefNav does instead
BeliefNav behaves like a careful human guide who is new to the building but thinks clearly.

1. **It admits doubt.** If the user could be on floor 4 or floor 5, it keeps both possibilities alive instead of picking one.
2. **It asks for the one look that settles the doubt.** It works out which direction the user should point the camera to learn the most, for example "point at the sign above the door on your left". Reading a room plate such as "CR 504" usually settles the floor at once.
3. **It still lets the user start walking.** If both possibilities agree on the first part of the route ("walk straight about 15 m to the junction"), it gives that part right away, because it is correct either way. The walk itself often brings the deciding view.
4. **It understands needs, not just room names.** "I need to print" may be served by the library printer, the copy counter or a department office. BeliefNav finds all reasonable options and says how likely each one is to work right now, using opening hours and timetables.
5. **It plans for failure.** It orders the options so that the expected walking is smallest: "library printer first, it is close and probably open; if that fails, the copy counter is 40 m further".
6. **It checks on arrival.** The camera looks for a "CLOSED" sign or a missing printer. If the first option fails, guidance moves straight to the next one.
7. **It needs no wall hardware and no special phone.** It runs on a Samsung Galaxy A56, which does not even have a barometer (the pressure sensor some phones use to guess the floor).

**One-time setup per building.** Someone walks the building once with the phone in capture mode. A GPU server turns the recording into a 3D map with signs, rooms, useful objects and a walking graph. A person then reviews and corrects the result in a web tool called Map Studio and publishes it. From then on, anyone can use the app.

---

## 2. Who it is for

| Group | What they need from BeliefNav |
|---|---|
| **Visitors and new students** | Say a need instead of a room number. Guidance they can trust, that is never confidently wrong |
| **Low-vision users** | Large text, high contrast, audio-first guidance, full screen-reader support, signs read aloud (section 11) |
| **Wheelchair users and people who avoid stairs** | Step-free routes through lifts and ramps, wide-enough corridors, guidance that works with the phone mounted or held low (section 11) |
| **Map operators** (the team, later department staff) | A quick, repeatable scan routine and a short review in Map Studio |
| **Building administration and offices** | Update opening hours, services and timetables without touching code or re-scanning |
| **Researchers, examiners, reviewers** | Measurable claims, ablations, datasets, honest reporting |
| **Study participants** | Informed consent, privacy (no images kept by default), safety while walking |

The app has one interface for everyone. Accessibility modes change presentation and routing, not the core system, so the same belief, planning and verification work for all users.

---

## 3. The problem, stated precisely

Indoor AR navigation carries **two kinds of uncertainty**, and existing systems ignore both.

| Uncertainty | Where it comes from | What systems usually do | What goes wrong |
|---|---|---|---|
| **Where am I?** (pose) | Look-alike floors and corridors (*perceptual aliasing*), blank walls, drift of the phone's motion tracking (worst on stairs and in lifts) | Trust the single best camera match | The user is placed on the wrong floor with high confidence, and the arrows point the wrong way |
| **Where should I go?** (destination) | A need can be met by several places, each of which may be closed, busy or broken | Assume one exact destination, or pick the top guess | Wasted walking, dead ends, no backup plan |

Two facts make the first problem worse than it looks. Retrieval accuracy of place recognition drops sharply when floors are pooled (Recall@1 falls to roughly 58 to 66 percent in published multi-floor tests), and the wrong answers are not low-confidence answers. A system that does not represent its own doubt cannot know when it is wrong.

---

## 4. The core idea: two beliefs, and acting on them

BeliefNav treats navigation as **acting under two uncertainties at once**. It keeps two explicit, calibrated beliefs and chooses actions that reduce them while moving the user toward a place that satisfies the need.

```mermaid
flowchart LR
  subgraph PoseBelief["Belief 1: where am I?"]
    A1[ARCore motion tracking] --> B1[Multi-hypothesis floor and place belief]
    S1[Server camera fixes, several hypotheses, calibrated] --> B1
    T1[Room plates and signs read by OCR] --> B1
    W1[Wi-Fi scans, stairs and lift events] --> B1
  end
  subgraph NeedBelief["Belief 2: where can my need be met?"]
    Q[Need: 'I need to print'] --> C2[Candidate set with a coverage guarantee]
    K[Opening hours, timetables, verified objects] --> C2
    C2 --> P2[Visiting order with the least expected walking]
  end
  B1 --> D{Decision layer}
  P2 --> D
  D -->|unsure where| ACT[Prompt: point the camera at the sign on the left]
  D -->|unsure, routes agree| ROB[Instruction valid on every floor: walk straight 15 m]
  D -->|sure| AR[World-locked AR route]
  D -->|near a candidate| VER[Camera check, replan if it fails]
```

The key move is that a belief is not just displayed. It decides what the app does next: show a precise AR route, give an instruction that is safe under every hypothesis, ask for a specific camera view, or check a place on arrival.

---

## 5. How the system works end to end

BeliefNav has three stages. `ARCHITECTURE.md` describes each in depth.

| Stage | Who | Where it runs | What happens |
|---|---|---|---|
| **1. Capture** | Map operator | Phone (capture mode of the app) | Walk each floor, both directions, with short 360 degree turns at junctions. Tap the floor number, stairs, lift doors and points of interest. The app records images, ARCore poses, intrinsics, IMU, Wi-Fi and depth |
| **2. Build** | Mapping pipeline, then a reviewer | GPU server (batch), then Map Studio in a browser | The pipeline builds the 3D map, text anchors, place graph, navigation graph and localizability map, and prints a quality report. In **Map Studio** a person checks and fixes rooms, objects and graph edges, adds opening hours, services and timetables, and publishes a versioned map |
| **3. Use** | Visitor | Phone app plus the server | The phone tracks with ARCore, reads signs, keeps the belief, decides and renders. The server answers relocalization, need and verification requests |

**Division of labour (decision D-0003).** The phone does everything that must be real-time or local: tracking, rendering, on-device text reading, the belief filter, prompts, routing and decisions. The GPU server does everything heavy: image retrieval, feature matching, pose solving, and all language and vision model work. They talk over HTTPS on the campus network: a phone on campus Wi-Fi calls the server's campus address directly (D-0081).

**What happens in a typical session.**
1. The user opens the app. The map bundle for the building is already on the phone. ARCore starts tracking.
2. The app sends a camera frame with its exact ARCore pose to the server. The server returns up to five pose hypotheses, deliberately including the best one from every other floor that looks similar.
3. The belief filter on the phone weighs those hypotheses with what else it knows (room plates seen, Wi-Fi, recent stairs). If one hypothesis is strong enough and certified safe, the app commits and shows a world-locked AR route.
4. If it is not sure, it either gives a route prefix that is valid on every floor, or asks the user to point the camera in the most informative direction.
5. The user says or types a need. The server returns a small set of places that, with a stated probability, contains one that works, plus the best visiting order.
6. Near each candidate, the camera checks it. If the place is closed or the object is missing, the plan updates and guidance moves on.

---

## 6. The algorithms, one by one

Each subsection says what the algorithm does, why, and the core rule. The precise formulation, with every symbol, is in `docs/07`.

### 6.1 Frames, and aligning the map with the AR world
Three coordinate frames matter. The **map frame M** is fixed for the building (metres, +y up, gravity along minus y, origin at the main entrance). The **ARCore world frame A** is created fresh in every app session; it is gravity-aligned too, but its origin and heading are arbitrary. The **camera frame** comes in two conventions: OpenGL for ARCore (minus z looks forward) and OpenCV for pose solving (plus z forward, plus y down). They differ by the flip `F = diag(1, -1, -1)`.

Because both M and A know where "down" is, the transform between them has only **four unknowns**: a shift in x, y, z and a turn about the vertical axis (yaw). BeliefNav estimates exactly these four with a small Kalman filter (an EKF). Estimating a full six-degree transform would let small pitch and roll errors tilt the whole AR world, which looks wrong and misleads.

A single localization result gives one measurement of this transform:

```
T_{M<-A} = T_{M<-C_cv} * F * T_{A<-C_gl}(t)^-1
```

The ARCore pose `T_{A<-C_gl}(t)` must be the pose **at the timestamp of the image that was sent**, taken from a short ring buffer, never "the current pose". Mixing these up is a classic latency bug.

**Two gates reject bad fixes before they touch the filter.**
- *Gravity gate:* a correct fix between two gravity-aligned frames has almost no tilt. If the measured transform is tilted by more than 4 degrees, it is rejected. This costs nothing and catches many wrong matches.
- *Mahalanobis gate:* the fix must be statistically consistent with the current estimate (chi-square test at 99.9 percent).

**Rendering is rate-limited.** AR content follows a smoothed copy of the estimate that moves at most 0.25 m/s and 8 degrees/s. A large correction is shown as an explicit "re-aligning" moment, never a silent jump.

### 6.2 Relocalization on the server
For each query image the server:
1. computes a global descriptor (MegaLoc) and finds the 30 most similar mapping keyframes;
2. groups them by floor and place and keeps up to six groups, **always including the best group of every floor that appeared**, so the other-floor explanation is never thrown away;
3. matches local features (ALIKED keypoints, LightGlue matcher) against the best keyframes of each group, which gives 2D-to-3D correspondences;
4. solves the camera pose with a robust P3P solver (PoseLib, LO-RANSAC) and checks it against the phone's gravity direction;
5. estimates the pose covariance from the reprojection residuals;
6. computes features of each hypothesis (inliers, inlier ratio, retrieval similarity, the margin to the best other-floor candidate, reprojection error) and turns them into a **calibrated probability that the hypothesis is correct**, `p_correct`.

It returns at most five hypotheses with `p_correct >= 0.05`. For blank corridors with few keypoints, a dense matcher (RoMa v2) is the fallback, lifted to 3D through stored depth.

### 6.3 The floor belief (contribution C1)
The belief is a **mixture of up to six Gaussian hypotheses** over the 4-DoF alignment. Each hypothesis also carries a floor number and a place on the navigation graph. A typical ambiguous belief has two or three components that differ mainly in floor.

**When server hypotheses arrive**, the filter:
1. associates each one to the component it fits best (both gates must pass) and runs a Kalman update on that component;
2. re-weights components by how well they are supported. A component that predicts a view where localization usually works, yet receives no supporting fix, **loses weight** (this is negative evidence, through the detection probability `p_D` read from the localizability map);
3. spawns a new component from any strong hypothesis that matches nothing (this is how the other-floor possibility enters);
4. normalizes, prunes tiny components and merges duplicates.

**Evidence that needs no barometer.**
- **Scene text.** The phone reads text with ML Kit. For each hypothesis, the map predicts which text anchors should be readable from there, taking distance and angle into account (a 25 mm plate letter is readable only within about 0.8 m in a 640x480 frame, about 2.3 m in a 1080p frame). Reading a string that should be visible supports the hypothesis. Reading a string that exists in the map but should *not* be visible from there counts strongly against it. Strings that appear everywhere ("EXIT") carry little weight automatically. The likelihood uses the **measured** OCR confusion rate between digits such as 2 and 3, because an optimistic rate makes a single misread commit to the wrong floor.
- **Wi-Fi.** Android limits foreground scans to four every two minutes, so Wi-Fi is a sparse, optional cue. When a scan arrives, it is compared with the fingerprints recorded during mapping near each hypothesis.
- **Motion.** A stair climb shifts each hypothesis by the number of floors climbed, estimated from ARCore height change. A lift ride (tracking pause plus the typical acceleration pattern) re-creates hypotheses on every floor the lift serves, and the app may ask one tap: "which floor did you get off at?".
- **Map matching.** A hypothesis whose predicted path walks through walls loses weight.

**Fusion that does not overclaim.** The cues are correlated (a room plate and the visual match often come from the same image), so simply multiplying their likelihoods would be over-confident. BeliefNav fuses them **log-linearly** with fitted weights per cue, then recalibrates the fused floor probability.

### 6.4 Commitment and integrity
The belief **commits** (and only then shows precise world-locked arrows) when the strongest component's weight is at least `tau_commit` and its 95 percent horizontal error ellipse is under 1.5 m.

`tau_commit` is not guessed. It is the smallest threshold whose **upper confidence bound on the wrong-commit rate** meets the integrity target (for example at most 1 percent), certified with the Learn-then-Test procedure on held-out sessions. In the CPU prototype this gave 0.29 percent wrong commits at 98.7 percent availability with camera prompts, against a 50 percent wrong-floor rate for "trust the best fix".

The system logs **integrity events**: being committed while actually on the wrong floor or more than 2 m off. The evaluation reports this misleading-information rate next to availability, in the vocabulary of navigation integrity.

### 6.5 Camera prompts chosen by information gain (contribution C2)
A robot can choose where to look. A person cannot be steered, but can be asked. When the belief is ambiguous, the app considers a small set of requests: turn the phone by 0, plus or minus 45, 90 or 135, or 180 degrees, or take a few steps to a neighbouring node. For each request it predicts what each hypothesis would see, using stored **view signatures** (a compact image descriptor, the text anchors readable from that spot and direction, and the measured localizability of that view).

It then picks the request with the highest **expected information gain per second of effort**:

```
IG(a) = H(w) - sum over outcomes o of P(o | a) * H(w | o, a)
pick a* = argmax IG(a) / (effort(a) + 1 s)
```

Two hypotheses that would see different room plates in some direction are told apart strongly by that direction. The prompt appears as an arrow at the screen edge, with a haptic tick when the phone points the right way. Once aligned for 300 ms, the app captures a high-resolution frame, reads it and sends a priority query. If no request is worth at least 0.1 bit, the app falls back to the common-prefix instruction.

### 6.6 Instructions that are right on every floor (contribution C3)
While not committed, the app computes the route to the target under each likely hypothesis, expressed from the user's own point of view (turn by this angle, walk this far). It finds the **longest common prefix** of those routes (turns within 30 degrees, distances within 25 percent or 3 m). If the shared part is at least 4 m long, it is given as guidance and drawn anchored in the AR session frame, so it stays correct whichever hypothesis is true.

Among the valid prefixes, the app prefers the one whose predicted views carry the most information per metre. Walking then *is* the disambiguating action, and a camera prompt is needed only when no valid prefix is informative.

### 6.7 Routing
Routes are computed with A* on the **line graph** of the navigation graph, where states are directed edges. This lets the cost include turns (a 90 degree turn costs more than going straight), floor changes, accessibility (step-free mode removes stairs) and, optionally, a reliability term that prefers corridors where localization works well, limited to at most 10 percent extra length. Off-route detection uses cross-track distance (more than 3 m for more than 3 s) and backward progress, with hysteresis.

### 6.8 Understanding a need
1. **Expand.** The language model rewrites the need into the affordances that could serve it ("print" becomes printer, copy counter, library with printing).
2. **Retrieve.** A text embedding model finds the 40 most relevant places and objects in the place graph, plus any place whose name matches a named entity in the request ("Dr. Rao's cabin").
3. **Score.** For each candidate, the local model answers "Can this place satisfy the need right now? Yes or No", and the score is the probability of "Yes" read from token log-probabilities. Log-probabilities are exact and cheap with an open model served locally.
4. **Calibrate.** A small logistic calibrator combines the model's log-odds with retrieval similarity and affordance overlap.

### 6.9 Conformal search sets (contribution C4)
The need service returns a **set** of candidates that, with probability at least `1 - alpha`, contains **at least one** place that satisfies the need. One working place is enough, so the guarantee is on "at least one", not on all.

```
calibration score per past need m:  r_m = 1 - (best calibrated score among its true satisfying places)
threshold: q_hat = a quantile of {r_m}
set:       C(q) = { c : 1 - score(q, c) <= q_hat }
```

Three refinements make it fit for a real deployment:
- **PAC quantile.** The plain quantile holds only on average over calibration draws. A binomial-corrected quantile makes coverage hold for *this* calibration set with probability at least `1 - delta`.
- **Mondrian classes.** Calibrating separately per need class (basic, academic and admin, medical and safety, comfort, named place) prevents one class from being under-covered.
- **Cost-aware sets.** Standard conformal methods minimize set size. For navigation what matters is **expected walking to satisfaction**. BeliefNav scores candidates as `score - lambda * distance / d_ref` and chooses `lambda` on a separate split by minimizing the expected walking of the search each set induces. Coverage still holds for every fixed `lambda`.

If the set is too large (more than 6), the app asks one clarifying question ("a full meal or a quick snack?"). If it is empty, it routes to the help desk.

### 6.10 The visiting order
Given candidates with satisfaction probabilities `p_i` (calibrated score times an availability prior from opening hours and timetables) and walking distances on the graph, the order that minimizes expected walking is found by an **exact dynamic program** over subsets:

```
J(S, l) = min over c not in S of [ d(l, c) + (1 - p_c) * J(S + {c}, c) ]
```

It is instant for up to 12 candidates. Greedy rules (nearest first, most likely first, best ratio) are kept as baselines. The first leg uses the belief-averaged distance, because the start position is itself uncertain.

### 6.11 Checking on arrival
Within about 6 m of a candidate, the app captures a frame, reads it on the phone for words such as "CLOSED" or "OUT OF ORDER", and asks the server's vision-language model a templated yes or no question ("Is there a working printer?"). The answer updates the candidate's probability with Bayes' rule, using the verifier's **measured** sensitivity and specificity. Below 0.2, the candidate is marked failed and the dynamic program is solved again from where the user stands. The user can always override with one tap.

### 6.12 A certified closed loop
A simple bound such as "coverage minus verifier error" ignores verifier false positives and the effect of the stopping rule. BeliefNav instead treats the conformal parameters and the verifier's acceptance threshold as one parameter, estimates the probability of a bad outcome (ending at a place that does not work, or exhausting the set) by replaying calibration needs through the whole procedure, and applies **Learn-then-Test** to certify the settings whose bad-outcome rate is at most `alpha_out` with probability at least `1 - delta`. Among certified settings it picks the one with the least expected walking.

### 6.13 The decision layer
About twice a second, a simple ordered rule table reads both beliefs and picks one action:

| Condition (checked in order) | Action |
|---|---|
| Never localized | **Initialize:** ask the user to pan slowly, send priority queries |
| Entropy above 0.5 bit and a prompt is worth it | **Disambiguate:** camera prompt |
| Not committed, common prefix at least 4 m | **Robust guide:** prefix instruction |
| Committed | **Guide:** world-locked ribbon, turn arrows, distance |
| Near the current candidate | **Verify:** check, replan on failure |
| Candidate set too large before leaving | **Ask:** clarifying question |

The table is deliberately simple so it is transparent and testable.

### 6.14 Every probability is calibrated
No number in the system is trusted raw. Fix correctness, PnP covariance scale, OCR error rates, the Wi-Fi kernel, the prompt observation model, need scores, the conformal threshold, verifier accuracy, the fused floor posterior and the cost trade-off are each fitted on held-out data, and their quality is reported with reliability diagrams and expected calibration error (ECE). Data splits are by session for localization and by template and annotator for needs, so nothing leaks between fitting and testing.

---

## 7. The map: what is built once per building

The full pipeline is in `docs/08`. In short:

1. **Scan protocol.** Two people, about one to one and a half days for a 4 to 6 floor block. Every corridor in both directions at a slow walk, phone at chest height, a 360 degree turn at every junction and door. One continuous session per staircase between each floor pair (these "bridges" connect the floors). Lift lobbies on every floor. A second session at a different time of day is kept **only** for evaluation and localizability. Floor labels are tapped at the start and after every climb.
2. **Reconstruction.** Keyframes are chosen by motion and sharpness. Image pairs are selected by sequence, by ARCore proximity, and by retrieval, but a retrieval pair is **only kept if both frames carry the same floor label** (or one is on a staircase bridge). This rule is what stops two identical corridors on different floors from being fused. COLMAP 4.x reconstructs the map with ARCore position priors, then the result is aligned to gravity and metric scale.
3. **Quality report.** Registration rate (target at least 95 percent), reprojection error (median below 1.5 px), per-floor height consistency, a cross-floor contamination check (must be zero), and a scale check against tape measurements (below 1 percent).
4. **Text anchors.** OCR on keyframes, strings normalized ("ISE - 204" becomes "ISE204"), lifted to 3D, clustered, and labelled as room codes, names or generic signs, each with a measured legibility distance.
5. **Affordance-annotated place graph.** Building, floor, area or room, object or point of interest. The navigation-critical part comes from reliable sources (rooms from door plates, points of interest from operator taps, knowledge from Map Studio). Automatic open-vocabulary detection, segmentation and captioning **adds** objects such as printers, water coolers, benches and sockets, with suggested affordances that a person confirms.
6. **Navigation graph.** A walkable mask from the walked paths and floor points, skeletonized into a graph with junctions, doors, stairs and lifts, widths and accessibility flags.
7. **Localizability map and view signatures.** For every graph node and eight headings: how often localization from that view actually succeeds (measured with the second session), which text is readable, and how similar the view is to views elsewhere (the aliasing score).
8. **Products.** A server map store (the 3D model, features, descriptors, graphs, calibrators) and a client bundle of at most 25 MB (navigation graph, floor rasters, text anchors, view signatures, public names for offline search). Everything is content-hashed and versioned. The server rejects a request whose map version does not match (HTTP 409).

**Map Studio** is the web app where a person reviews and completes the map: accept or fix rooms and objects, correct graph edges (a locked door, a one-way gate), add names, opening hours, services, access rules and class timetables, then publish a map version. Hours and timetables can change later without rebuilding the visual map. Map Studio also hosts the annotation tool for the need dataset.

---

## 8. What is new: the five contributions

The paper claims only these (full wording in `docs/03 §2`).

| ID | Contribution | Closest existing work | What they do not do |
|---|---|---|---|
| **C1** | **Integrity-aware multi-floor localization for phone AR, without a barometer.** A calibrated floor-and-place posterior, for look-alikes across and within floors, that fuses server hypotheses (including other floors), legibility-aware scene text with negative evidence, throttled Wi-Fi and stair or lift events, with a certified commitment rule and floor-level integrity metrics | LaMAR (radio priors), TextInPlace (text re-ranking), TWC-SLAM (text and Wi-Fi on LiDAR robots), SignLoc (robot sign cues), SAFEVPR (outdoor) | No calibrated floor posterior on a phone, no floor-level integrity metric, no commit rule for AR |
| **C2** | **The human as the actuator.** The phone chooses where the person should point the camera, by information gain over competing multi-floor hypotheses, with a measured localizability map, and a user study comparing disambiguation styles | Robot active localization (Hanlon ICRA 2024, ActLoc 2025), people answering questions (COSIT 2022, LangLoc ECCV 2026), fixed coaching text in ARCore and ARKit | Nobody chooses a camera direction for a person over multi-floor hypotheses |
| **C3** | **Instructions valid under every live hypothesis**, chosen so that walking itself resolves the doubt | Robot contingency planning over other agents' intents, accuracy-adaptive AR instructions (Mulloni 2011) | Not derived from the user's own competing location hypotheses |
| **C4** | **Conformal search for needs.** Candidate sets judged by expected walking to satisfaction, plus a Learn-then-Test-certified closed loop with an imperfect verifier | Conformal need-to-room sets for robots (Xu et al. 2025/26), expected-cost search for robots and drivers | No walking-cost-aware conformal sets, no certified outcome for a person with an imperfect verifier |
| **C5** | **A coupled real-building benchmark.** BMSCE-MF (phone localization with survey-grade ground truth on look-alike floors) and NeedQA-BMSCE (needs annotated with every satisfying place) | LaMAR, SlugTrails, ADVIO (no needs); DDN, IntentionNav, CitySeeker (simulated or outdoor) | No real building has both |

**Used and cited, never claimed:** the coarse-to-fine localization pipeline, the expected-cost dynamic program, the "at least one acceptable option" conformal construction, Mondrian conformal prediction and Learn-then-Test themselves, open-vocabulary scene graphs, uncertainty-adaptive AR in general, and intent-aware AR navigation on its own (Yang et al., ISMAR 2025). Each claim is defended by its own experiment, not by the combination.

---

## 9. How we prove it works

The evaluation (`docs/09`) maps every claim to experiments.

| Question | What is measured | Claim |
|---|---|---|
| RQ1: Is the localization pipeline strong? | Recall at standard thresholds with the correct floor, wrong-floor rate, latency, on InLoc, LaMAR and our building | Foundation |
| RQ2: Does the belief cut confidently wrong floors at equal availability? | Integrity versus availability curves, time to correct commit, ablations of every cue | C1 |
| RQ3: Do information-gain prompts and robust prefixes resolve doubt faster? | Time to correct commit against passive, random, verbal question, one-tap and generic coaching conditions | C2, C3 |
| RQ4: Do cost-aware conformal sets keep coverage with less walking, and does the certified loop hold? | Coverage per class at several alpha values, set size, walking at equal coverage, bad-outcome rate against the certified level | C4 |
| RQ5: End to end, is it better for real people? | Within-subjects study, N = 24, three conditions: 2D map, conventional AR, full BeliefNav. Success, time, distance, wrong-floor entries, NASA-TLX, SUS, trust | System |
| RQ6: Does calibration transfer, and what does it cost? | Held-out floor tests, latency, bandwidth, battery, GPU load, failure taxonomy | C5 and system |

**The decisive early experiment (gate G2).** Before building the research features, the team scans two look-alike floors, builds a standard pipeline, and measures how often it places queries on the wrong floor. At 10 percent or more, the C1 story is strong. Between 3 and 10 percent, C1 is broadened to integrity in general. Below 3 percent, more look-alike areas and public multi-floor data are added and the weight shifts to C2 to C4. This number goes into the paper's introduction.

**Ground truth** is independent of the evaluated system: a total-station survey of control points and AprilTags, and a separate dense capture for the reference reconstruction.

**Datasets released:** BMSCE-MF (blurred images, poses, ground truth, annotations) and NeedQA-BMSCE (800 to 1,200 needs, each annotated by two people with every satisfying place), subject to the college's written permission.

---

## 10. Targets

| Target | Value |
|---|---|
| Committed on the wrong floor | at most 1 percent of committed time |
| Time to the correct floor after a cold start or lift ride, with prompts | median at most 10 s |
| AR arrow placement error at checkpoints | median at most 0.35 m, p90 at most 0.8 m |
| Need sets contain a working place | at least 90 percent at alpha = 0.1, median set size at most 3 |
| End-to-end need satisfaction in the user study | at least 90 percent, with less walking than greedy baselines |
| Fix latency, phone to server to phone | p50 at most 400 ms |
| Need query latency | p50 at most 2.5 s |
| Rendering on the Galaxy A56 | at least 30 fps; 30-minute thermal soak at median 28 fps or more |
| Battery | at most 20 percent per 30 minutes of guidance (reported) |
| Usability | SUS at least 75, lower workload than both baselines |

These are design targets. Where physics or the literature makes a target uncertain, it is reported rather than promised.

---

## 11. Accessibility: one app for everyone

The default interface is designed for everyone. Two modes adapt it further. Both can be switched on during onboarding ("How do you get around?" and "Do you want larger text and spoken guidance?") and changed any time in settings. They can be combined. Full specifications are in `UX.md`.

**Low-vision mode**
- Text scales to at least 200 percent without breaking layouts. A high-contrast theme (near-black background with light yellow and white, or the reverse).
- Audio-first guidance: every instruction, prompt and status change is spoken (text-to-speech), with distinct short sounds for "turn now", "aligned" and "arrived". Stronger haptic patterns.
- Full TalkBack support: every control labelled, logical focus order, live announcements of belief changes ("Not sure which floor yet").
- AR overlays drawn thicker and in high-contrast colours. A "read the sign" button speaks the text the camera sees.
- Voice input for needs.

**Wheelchair and step-free mode**
- Routing removes stairs and prefers lifts and ramps. Corridors narrower than a set width and doors flagged as inaccessible are avoided. Need search ranks step-free candidates and accessible facilities (for example accessible restrooms) higher.
- Glance mode is the default: guidance by voice and haptics between decision points, because holding a phone up while wheeling is hard. The app tolerates a phone held low or mounted on the chair.
- The effort model for camera prompts accounts for the fact that turning a chair costs more than turning a phone.
- Open question for the scan protocol: the map is recorded at chest height, while a seated user holds the phone lower. Step 6 tests this and may add a seated-height pass on main corridors.

**Language.** The interface is English. Every user-facing string lives in resource files from the start, so a Kannada translation can be added without code changes. Need input in Kannada is translated on the server (FR-NEED-01). Whether to ship a Kannada interface is decided in Step 14 (`DECISIONS.md` D-0021).

---

## 12. Hardware, software and cost

| Role | What | Notes |
|---|---|---|
| Phone | Samsung Galaxy A56 5G: ARCore with Depth API, **no barometer** | The user, capture and study device. A second ARCore phone is required on user-study days |
| GPU server | NVIDIA GPU with at least 24 GB VRAM, at least 32 GB RAM (64 GB preferred), at least 300 GB free disk (1 TB preferred); details in `SERVER_REQUIREMENTS.md` | A college workstation on the BMSCE campus: RTX PRO 4500 Blackwell 32 GB, 64 GB RAM, Ubuntu 24.04 in WSL2 (D-0077); Step 5 sets it up |
| Dev laptop | Ryzen 7 7735HS, 12 GB RAM, no CUDA | Android Studio, editing, Map Studio development, Steps 1 to 4 |
| Network | Campus Wi-Fi (BMS_Students) straight to the server's campus address on port 8443 (D-0081) | p50 round trip at most 80 ms; 3 to 9 ms measured on the 5th floor of the PJ block (E-05-09) |
| Evaluation kit | AprilTags, laser distance meter, tape, power bank, archive HDD | Total station borrowed from Civil Engineering |

**Software stack.** Phone: Kotlin, Jetpack Compose, ARCore, OpenGL ES 3, ML Kit text recognition, OkHttp. Server: Python 3.12 with uv, FastAPI, PyTorch, hloc, LightGlue, ALIKED, MegaLoc, PoseLib, COLMAP 4.x, docTR, one vision-language model served by vLLM. Map Studio: React, TypeScript, Three.js. Versions are pinned in `versions.md`.

**Cost.** About 25,000 to 35,000 rupees minimum, 45,000 to 70,000 comfortable, assuming the GPU machine is provided. No paid AI API is used: every model runs locally.

---

## 13. Limits and main risks

**Limits (stated in the paper).**
- A one-time scan per building and a reachable server are required. Offline, the app falls back to a labelled degraded mode with name search only.
- Android only (ARCore). iOS is out of scope.
- Major renovations need a partial re-scan. Hours and timetables do not.
- Availability priors ("is the printer working?") are estimates until a camera check confirms them.
- Candidate failures are treated as independent; a block-wide power cut is not modelled.

**Main risks** (full register in `docs/12`).

| Risk | Mitigation |
|---|---|
| The look-alike floors fool the baseline less than expected (gate G2) | Broaden C1 to integrity in general, add more look-alike areas and public data, shift weight to C2 to C4 |
| The map fragments in long plain corridors | Dense coverage, ARCore priors, fixed-pose triangulation, line features |
| Look-alike floors merged in the map | Floor-label pair gating and a contamination check that must be zero |
| Phone overheats in long sessions | Thermal-adaptive policy, 30-minute soak test, short study blocks, second phone |
| GPU machine unavailable on a key day | Packaged setup, health check before visits, cloud GPU fallback |
| Language model scores poorly calibrated | Calibrator, Mondrian classes, clarifying questions, honest trade-off curves |
| Claude Code usage limits | Small focused sessions, `HANDOFF.md`, at most one or two background agents |

---

## 14. Glossary

| Term | Meaning |
|---|---|
| **Aliasing (perceptual)** | Different places that look the same to a camera, such as identical corridors on two floors |
| **ARCore** | Google's AR framework; gives the phone's 6-DoF motion, gravity, camera images, intrinsics and depth |
| **Availability (integrity sense)** | Fraction of time the belief is committed and guidance is precise |
| **Belief** | The system's probability distribution over where the user is, kept as a mixture of hypotheses |
| **Bundle (.bnav)** | The versioned map package the phone downloads |
| **Commit** | The state in which one hypothesis is trusted enough to show world-locked AR |
| **Common prefix** | The first part of the route that is the same under every live hypothesis |
| **Conformal prediction** | A method that turns scores into sets with a guaranteed coverage rate under exchangeability |
| **ECE** | Expected calibration error: how far predicted probabilities are from observed frequencies |
| **EKF** | Extended Kalman filter, used here for the 4-DoF map-to-AR alignment |
| **GMF** | Gaussian mixture filter, the multi-hypothesis belief |
| **Gravity gate** | Rejects a fix whose implied map-to-AR transform is tilted |
| **Information gain (IG)** | Expected drop in uncertainty (entropy) from an action |
| **Integrity** | How rarely the system is confidently wrong; measured as the misleading-information rate |
| **Learn-then-Test (LTT)** | A procedure that certifies parameter settings to meet a risk limit with high probability |
| **Localizability L(n, b)** | Measured probability that a query from node n facing heading b gives a correct fix |
| **Map Studio** | The web app for reviewing, annotating and publishing maps |
| **Mondrian CP** | Conformal calibration done separately per class |
| **NeedQA** | Our dataset of natural-language needs annotated with all satisfying places |
| **PnP** | Perspective-n-Point: solving a camera pose from 2D-3D matches |
| **Place graph** | Building, floors, rooms, objects and their affordances, hours and text |
| **SfM** | Structure from Motion: building a 3D map from many images |
| **VLM** | Vision-language model, one shared model for language scoring and image questions |
| **VPR** | Visual place recognition: finding similar mapping images for a query |

---

## 15. Where to read next

| If you want | Read |
|---|---|
| How the system is put together | `ARCHITECTURE.md` |
| The order of work, step by step | `STEPS.md` |
| Every decision and why | `DECISIONS.md` |
| Where the work stands now | `HANDOFF.md` |
| Screens, modes, colours, logo | `UX.md` |
| Requirements | `docs/04` |
| The math | `docs/07` |
| How the map is built | `docs/08` |
| How we evaluate | `docs/09` |
| Task IDs and acceptance tests | `docs/10` |
| Hardware and the server | `docs/11`, `SERVER_REQUIREMENTS.md` |
| Risks | `docs/12` |
| Rules for working in this repository | `CLAUDE.md` |
