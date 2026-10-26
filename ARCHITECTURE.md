# BeliefNav: Architecture

This document describes how BeliefNav is put together: the stages, the components, the contracts between them, how data flows, where everything runs, and how it is tested. `PROJECT.md` explains *what* the system does and *why*. The detailed specs (`docs/05`, `docs/06`, `docs/08`) hold the fine print. When this document and a spec disagree, fix one of them in the same commit; never leave both.

---

## Contents

1. [Three stages: capture, build, use](#1-three-stages-capture-build-use)
2. [Principles](#2-principles)
3. [System context](#3-system-context)
4. [Components](#4-components)
5. [Repository layout](#5-repository-layout)
6. [Frames, time and versions](#6-frames-time-and-versions)
7. [Interfaces and data contracts](#7-interfaces-and-data-contracts)
8. [Runtime flows (online)](#8-runtime-flows-online)
9. [Offline flows (capture and build)](#9-offline-flows-capture-and-build)
10. [Guidance states](#10-guidance-states)
11. [Configuration, logging and experiments](#11-configuration-logging-and-experiments)
12. [Deployment](#12-deployment)
13. [Security and privacy](#13-security-and-privacy)
14. [Failure handling and degraded modes](#14-failure-handling-and-degraded-modes)
15. [Performance budgets](#15-performance-budgets)
16. [Testing architecture](#16-testing-architecture)
17. [Observability and operations](#17-observability-and-operations)
18. [Technology stack](#18-technology-stack)
19. [Traceability](#19-traceability)

---

## 1. Three stages: capture, build, use

BeliefNav is split into an **offline side**, which runs once per building (plus updates), and an **online side**, which runs every time someone navigates. They share one set of contracts: the map store, the client bundle and the schemas.

```mermaid
flowchart LR
  subgraph OFF["OFFLINE: once per building"]
    direction TB
    CAP["1. CAPTURE<br/>Android app, capture mode<br/>(operator walks the building)"]
    PIPE["2a. BUILD: mapping pipeline<br/>GPU server, batch CLI<br/>beliefnav-map &lt;stage&gt;"]
    STUDIO["2b. BUILD: Map Studio<br/>web app in a browser<br/>review, annotate, publish"]
    STORE[("Map store<br/>versioned, content-hashed")]
    CAP -->|session folders, rsync| PIPE
    PIPE -->|draft map version + QA report| STORE
    STORE <-->|Studio API| STUDIO
  end
  subgraph ON["ONLINE: every navigation"]
    direction TB
    APP["3. USE: Android app, user mode<br/>ARCore, OCR, belief, decisions, AR"]
    SRV["Online services on the GPU server<br/>localize, need, verify"]
    APP <-->|HTTPS over campus Wi-Fi| SRV
  end
  STORE -->|published version| SRV
  STORE -->|client bundle .bnav| APP
```

| Stage | Program | Runs on | Input | Output |
|---|---|---|---|---|
| 1. Capture | `apps/android`, capture mode | Phone | The operator's walk and taps | A session folder: images or MP4, poses, intrinsics, IMU, Wi-Fi, depth, annotations |
| 2a. Build: pipeline | `server/mapping` (`beliefnav-map`) | GPU server, batch | Session folders | A **draft** map version: 3D model, features, text anchors, place graph, navigation graph, localizability, calibrators, QA report |
| 2b. Build: Map Studio | `apps/map-studio` + the Studio API in `server/api` | Browser on any laptop; API on the server | A draft map version | A **published** map version and its client bundle. Also: knowledge edits (hours, timetables) at any time, and NeedQA annotations |
| 3. Use | `apps/android` user mode + `server/api` online services | Phone + GPU server | A published map, the user's camera and needs | Guidance, prompts, need plans, arrival checks, study logs |

The split matters for three reasons. The heavy mapping work never competes with online serving (they are scheduled apart on the GPU). A person stays in the loop for anything the automation might get wrong, without slowing the online path. And the online system only ever sees published, versioned maps, so a half-finished edit cannot reach a user.

---

## 2. Principles

1. **One tracker on the phone.** ARCore is the only visual-inertial tracker. Everything else corrects ARCore; nothing competes with it for the camera, CPU or IMU (D-0001).
2. **Heavy vision and language on the server.** Retrieval, matching, pose solving, model inference and mapping run on the GPU server. The phone does what must be real-time and local (D-0003).
3. **Probabilities, not point estimates.** Location is a belief with a floor variable. A need is a calibrated candidate set. The decision layer acts on both (D-0005, D-0009).
4. **Every probability is calibrated** and its calibration is tested (`docs/07 §9`).
5. **Graceful degradation.** Every cue is optional at run time. The app says what state it is in ("not sure which floor", "re-aligning", "offline") instead of drawing wrong arrows.
6. **One implementation per algorithm.** Phone-side algorithms are pure Kotlin/JVM modules that run unchanged in the app, in unit tests and in the replay runner. Frame math exists once per language and both are tested on the same golden fixtures (D-0023).
7. **Contracts first.** Schemas for APIs, bundles and event logs are written and versioned before the code that uses them, and tested on both sides.
8. **Reproducible by construction.** Every map, model, calibrator and prompt template is versioned and hashed. Every session can be replayed. Every experiment logs its full configuration.
9. **No building hardware.** No beacons, markers or tags in the deployed system. AprilTags are used only to measure ground truth.

---

## 3. System context

```mermaid
flowchart LR
    U([Visitor or student<br/>with an Android phone]) -- "need (text or voice), camera, motion" --> APP[BeliefNav app]
    APP -- "localize, need, verify<br/>HTTPS over campus Wi-Fi" --> SRV[BeliefNav server<br/>GPU machine]
    OP([Map operator]) -- "walks the building,<br/>taps floor, stairs, lifts" --> CAP[Capture mode]
    CAP -- "session upload" --> MAP[Mapping pipeline]
    ADM([Admin or office staff]) -- "hours, timetables,<br/>place edits" --> STU[Map Studio]
    REV([Reviewer]) -- "fix rooms, objects,<br/>graph edges; publish" --> STU
    ANN([Annotators]) -- "NeedQA labels" --> STU
    STU <--> SRV
    MAP --> SRV
    SRV -- "bundle download" --> APP
    RES([Researchers]) -- "experiments, replays,<br/>datasets" --> SRV
```

---

## 4. Components

### 4.1 Android app (`apps/android`)
One app with three modes. **User mode** is what visitors see. **Capture mode** is for map operators. **Study mode** is for the user study (consent, participant ID, locked conditions, logging). Modes other than user mode are hidden behind a developer setting.

| Module | Kind | Responsibility |
|---|---|---|
| `app` | Android | Jetpack Compose UI, navigation, dependency injection, settings, onboarding, accessibility modes, text-to-speech and haptics |
| `ar` | Android | ARCore session, camera configuration, frame ring buffer (poses, intrinsics, timestamps; no image objects), high-resolution texture readback, route rendering in OpenGL ES 3 (D-0182) |
| `capture` | Android | Mapping-session recorder (`docs/08 §3`): Recording API with a custom pose track, or JPEG frames; IMU; Wi-Fi; depth; operator annotations |
| `net` | Android | API client (OkHttp, kotlinx.serialization), retries, priority queue, offline queueing, map-version pinning, bundle download |
| `need` | Android | Need input (text, speech), candidate list, clarifying questions, verification controller |
| `studylog` | Android | Event logging for study mode and replay; export |
| `core-contracts` | **Pure Kotlin/JVM** | Shared contracts: the phone-side config objects with their cross-language hash, and the serialization models of the API, event log and bundle |
| `core-frames` | **Pure Kotlin/JVM** | SE(3) and 4-DoF math, axis conventions, conversions, sensor-to-ARCore clock conversion (`ClockMap`) |
| `core-map` | **Pure Kotlin/JVM** | Loads a client bundle (hash-checked) and answers building questions: floor heights, nearest place, view signatures, visible text anchors, walkable space, lifts, stairs, Wi-Fi fingerprints |
| `belief` | **Pure Kotlin/JVM** | 4-DoF EKF, gates, Gaussian mixture belief, text, Wi-Fi and motion evidence, integrity state |
| `active` | **Pure Kotlin/JVM** | Information-gain action selection over view signatures |
| `routing` | **Pure Kotlin/JVM** | Line-graph A*, accessibility and reliability costs, common-prefix extraction, off-route detection, named-destination search |
| `decision` | **Pure Kotlin/JVM** | The dual-belief decision layer (`docs/07 §8`) and the guidance state machine (section 10) |
| `replay` | **JVM command line** | Reads an event log (simulated or recorded), drives the pure modules exactly as the app does, writes the belief and decision trace. Interactive mode (one event per stdin line, one `{"out": [...]}` line back) lets the Python simulator close the loop for prompt experiments |

**Threads (`docs/06 §6`).** The GL thread runs `session.update()`, rendering and ring-buffer pushes at 30 Hz. A frame worker encodes JPEGs and runs OCR (about 1 Hz). The network scope handles requests with at most one `/localize` in flight per priority. The belief loop predicts at 10 Hz and updates on events. Sensor listeners run at 100 to 200 Hz. Heavy work never runs on the GL thread.

### 4.2 Server (`server/`)
A Python 3.12 workspace managed with uv. One FastAPI process serves the online API and the Studio API. vLLM runs as a separate local process.

| Package | Responsibility |
|---|---|
| `beliefnav_core` | Frame math (same golden fixtures as Kotlin), Pydantic schemas, config objects, the calibration toolkit (logistic, isotonic, temperature, ECE, reliability diagrams, Learn-then-Test, PAC conformal quantiles) |
| `api` | FastAPI app: online endpoints, Studio endpoints, auth (per-device keys), map-version checks, request logging |
| `localization` | Retrieval, place clustering that keeps other floors, LightGlue matching, gravity-checked PnP, covariance, fix calibrator, dense fallback, doppelganger score |
| `need` | Expansion, retrieval, log-prob scoring, calibrator, Mondrian conformal sets with the PAC quantile, cost-aware selection, clarification, availability, the visiting-order DP, explanations |
| `verify` | VLM yes or no questions with log-probs, OCR keyword rules, verifier calibration |
| `mapping` | The `beliefnav-map` CLI: one resumable stage per step of `docs/08` (keyframes, features, pairs, sfm, align, qa, text, scenegraph, navgraph, localizability, bundle) |
| `sim` | Synthetic buildings with look-alike floors, scenario generators, event-log writers for the replay runner, synthetic need sets |
| `eval` | Benchmarks, metrics, ablation runners, plots, statistical tests, report generation |

The **VLM runtime** is one vLLM server on `127.0.0.1:8000` with one 4-bit vision-language model shared by every language and vision call (D-0016), capped with `--gpu-memory-utilization`.

### 4.3 Map Studio (`apps/map-studio`)
A web app for people who build and maintain maps. React, TypeScript and Three.js, built with Vite. It runs in any browser on the tailnet and talks only to the Studio API.

| Area | What a user can do |
|---|---|
| **Versions** | See draft and published map versions, their QA reports and diffs; publish a draft; roll back |
| **3D view** | Point cloud and keyframe cameras per floor, with the navigation graph and text anchors drawn on top |
| **Navigation graph** | Move, add and delete nodes and edges; mark doors locked, one-way, stairs, lift, ramp; set widths and accessibility flags |
| **Places and objects** | Accept, reject, merge or edit auto-proposed rooms, points of interest and objects; set names, aliases, categories and affordances, using the best-view image crop |
| **Knowledge** | Opening hours, services, access rules, availability priors; import class timetables from CSV. Saved without rebuilding the visual map |
| **NeedQA annotation** | For each need and context time, mark every satisfying place using search, the map and place cards; two annotators and adjudication |
| **QA** | Map quality metrics, cross-floor contamination check, coverage of rooms by text anchors |

Map Studio never edits a published version in place. Edits create a new draft; publishing builds a new client bundle and a new content hash.

### 4.4 Shared contracts
- `schemas/`: JSON Schemas for the API messages, the belief summary, the map products and bundle, and event logs (`schemas/<family>/v1/`). Generated from the Pydantic models in `beliefnav_core.schemas`, checked into git; the Kotlin models in `core-contracts` read and write the same example payloads (`fixtures/payloads`). The OpenAPI document of every endpoint is generated from the FastAPI app once it exists (Step 9).
- `fixtures/`: a synthetic two-floor mini-building with identical corridors and different room numbers, golden frame transforms, golden localization queries, and small event logs. Every CI run uses only fixtures.

---

## 5. Repository layout

```
Belief-Nav/
├── apps/
│   ├── android/          # Kotlin app and pure Kotlin/JVM engine modules (section 4.1)
│   └── map-studio/       # Map Studio web app (section 4.3)
├── server/               # Python workspace (section 4.2)
├── schemas/              # JSON Schemas and OpenAPI (versioned)
├── fixtures/             # synthetic building, golden tests, small logs
├── tools/                # hooks, style checker, sysmon, server setup scripts
├── design/               # logo and brand assets
├── docs/specs/           # specification set (docs/02 to docs/17)
├── .claude/              # Claude Code settings and skills
├── .github/workflows/    # CI
├── PROJECT.md  ARCHITECTURE.md  STEPS.md  DECISIONS.md  HANDOFF.md
├── UX.md  EXPERIMENTS.md  PRIVACY.md  THIRD_PARTY.md
├── SERVER_REQUIREMENTS.md  versions.md  README.md  CLAUDE.md
```

Folders appear when the step that needs them starts. Large data never enters git: it lives under `$BELIEFNAV_DATA` on the machine that uses it.

---

## 6. Frames, time and versions

These are hard rules. Code that breaks them is a bug even if tests pass.

**Frames (`docs/07 §1`).**
| Frame | Convention |
|---|---|
| Map M | Metres, right-handed, **+y up**, gravity along minus y, origin at the main entrance, ground-floor main corridor along +x |
| ARCore world A | +y up, gravity-aligned, origin and yaw arbitrary per session |
| ARCore camera C_gl | OpenGL: x right, y up, minus z forward |
| OpenCV camera C_cv | x right, y down, +z forward |

- `T_{X<-Y}` maps points from Y into X. The flip `F = diag(1, -1, -1)` converts between the camera conventions.
- Use ARCore `Camera.getPose()` with images and PnP; `getDisplayOrientedPose()` only for drawing.
- All frame math lives in `core-frames` (Kotlin) and `beliefnav_core.frames` (Python), tested on the same golden fixtures. Nowhere else.

**Time.**
- A localization query always pairs an image with the ARCore pose **of the same frame timestamp**, read from the ring buffer.
- ARCore frame timestamps have an undefined base; on the Galaxy A56 it is the boot clock, the clock of Android sensor timestamps (`elapsedRealtimeNanos`, includes deep sleep), so sensor times need no conversion there (test T4, D-0071). The app logs `(elapsedRealtimeNanos, nanoTime)` pairs at session start and every 60 s, so a phone whose ARCore uses `System.nanoTime()` is converted instead (`ClockConfig.arcore_clock`). The residual is validated by gyro versus ARCore rotation cross-correlation (under 5 ms; 0.17 ms on the A56).

**Versions.**
- `map_version` is a content hash. Phone and server must agree; a mismatch returns HTTP 409 and the app downloads the new bundle.
- Every model is pinned with its sha256, every prompt template has a version tag, every calibrator is stored with the map version it was fitted on. All are listed in `versions.md` and in each map's `manifest.json`.

---

## 7. Interfaces and data contracts

### 7.1 Online API (phone to server)
All requests carry `X-API-Key` (per device) and `map_version`. Bodies are JSON, with images as multipart JPEG.

| Endpoint | Purpose | Request (summary) | Response (summary) | Budget |
|---|---|---|---|---|
| `GET /healthz` | Liveness and versions | none | status, map versions, model hashes | 50 ms |
| `GET /v1/bundle/{building}` | Client bundle | current version (optional) | `.bnav` zip, or 304 | n/a |
| `POST /v1/localize` | Relocalization | JPEG, intrinsics, `T_A_Cgl(t)`, gravity, `t_ns`, OCR strings, optional Wi-Fi, optional prior, priority | up to 5 hypotheses: pose, covariance, floor, place, features, `p_correct`; timings | p50 150 ms server-side |
| `POST /v1/need` | Need to plan | text, language, local time, belief summary, constraints (step-free), alpha, optional clarification answer | status (OK, CLARIFY, EMPTY), candidates with probabilities and explanations, conformal set, visiting order, expected cost | p50 2.5 s |
| `POST /v1/verify` | Arrival check | JPEG, candidate, question template, OCR strings | `p_yes`, answer, evidence | about 1 s |
| `POST /v1/feedback` | Arrival answers and consented surveys for the change flags (S14.8) | place, answer or ratings and a suggestion; no device identifier | 204 | n/a |
| `POST /v1/studylog` | Study export | zipped event log (consented sessions only) | ack | n/a |

Exact field lists are in `docs/06 §2` and become the OpenAPI document in `schemas/`.

### 7.2 Studio API (Map Studio to server)
Served by the same FastAPI app under `/v1/studio`, reachable only on the tailnet, with per-user accounts and roles (viewer, editor, publisher, annotator).

| Endpoint group | Purpose |
|---|---|
| `/versions` | List, diff, publish, roll back map versions |
| `/floors/{f}/cloud`, `/floors/{f}/raster` | Point cloud tiles and floor rasters for the 3D and 2D views |
| `/navgraph` | Read and patch nodes and edges of a draft |
| `/places` | Read and patch rooms, POIs and objects, with best-view crops |
| `/knowledge` | Hours, services, access, availability priors, timetable CSV import |
| `/qa` | QA metrics of a version |
| `/needqa` | Needs, assignments, annotations, adjudication |

### 7.3 Map store and client bundle
Defined in `docs/08 §9`. The server map store lives at `$BELIEFNAV_DATA/maps/<building>/<version>/` with a `manifest.json` (version, hashes, model IDs, frame convention, created time), the SfM model, local and global features, keyframe table, text anchors, scene graph and embeddings, navigation graph, localizability, Wi-Fi fingerprints and calibrators. The client bundle `<building>_<version>.bnav` (at most 25 MB) carries the navigation graph, floor rasters, text anchors, view signatures, public place names and client-side calibration.

### 7.4 Event logs (replay)
Every belief-relevant input on the phone is an event in a JSON-lines log: ARCore pose samples, tracking-state changes, server responses, OCR results, Wi-Fi scans, motion events, user actions, need plans and verification outcomes, each with a timestamp in the ARCore base. The same format is written by the app (study mode), by the simulator (`server/sim`) and read by the replay runner. The schema is versioned in `schemas/eventlog`.

### 7.5 Versioning rules
- Schemas use semantic versions. A breaking change bumps the major version, and both sides update in the same commit.
- `map_version` pins the map end to end (HTTP 409 on mismatch).
- Prompt templates are versioned files; results are always reported per template version.

---

## 8. Runtime flows (online)

### 8.1 Cold start and continuous localization
```mermaid
sequenceDiagram
    autonumber
    participant User
    participant App as App (ARCore + belief)
    participant Srv as Localization service
    User->>App: Opens the app (bundle cached)
    App->>App: ARCore tracking starts, gravity known
    App->>User: "Hold the phone up and look along the corridor"
    loop until committed
        App->>Srv: POST /v1/localize (JPEG, intrinsics, pose at t, gravity, OCR)
        Srv-->>App: up to 5 hypotheses with p_correct
        App->>App: gravity gate, Mahalanobis gate, mixture update, text/Wi-Fi/motion evidence
        alt ambiguous and a prompt is worth it
            App->>User: Camera prompt ("point at the sign on your left")
        else a common prefix exists
            App->>User: Prefix instruction ("walk straight about 15 m")
        end
    end
    App->>User: World-locked AR route (committed)
    loop while navigating
        App->>Srv: periodic or event-driven queries (0.3 to 1 Hz)
        Srv-->>App: hypotheses, filter update, rate-limited correction
    end
```

### 8.2 Need, plan, verify
```mermaid
sequenceDiagram
    autonumber
    participant User
    participant App
    participant Need as Need service
    participant VLM as Local VLM
    User->>App: "I need to print my assignment"
    App->>Need: POST /v1/need (text, time, belief summary, constraints)
    Need->>VLM: expand need into affordances
    Need->>Need: retrieve top 40 places
    Need->>VLM: batched yes/no scoring with log-probs
    Need->>Need: calibrate, conformal set, availability, visiting order
    alt set too large
        Need-->>App: one clarifying question
        User->>App: answer
        App->>Need: POST /v1/need (refined)
    end
    Need-->>App: set, probabilities, explanations, order, expected walk
    App->>User: options with likelihood and hours, then the route
    User->>App: arrives near candidate 1
    App->>Need: POST /v1/verify (frame, candidate, question)
    Need->>VLM: yes/no question about the frame
    Need-->>App: p_yes
    alt verified
        App->>User: "You have arrived. The printer is here."
    else failed
        App->>App: Bayes update, solve the order again, reroute
    end
```

### 8.3 Floor change without a barometer
```mermaid
sequenceDiagram
    participant App
    participant User
    participant Srv
    App->>App: motion detector sees a lift ride (tracking pause + acceleration pattern)
    App->>App: belief re-created on every floor the lift serves
    App->>User: optional one tap: "Which floor did you get off at?"
    App->>Srv: priority query in the lift lobby
    Srv-->>App: hypotheses (lobbies may look alike)
    App->>App: lobby signs, Wi-Fi and the tap answer as evidence, then commit
```

---

## 9. Offline flows (capture and build)

```mermaid
sequenceDiagram
    autonumber
    participant Op as Operator (phone)
    participant Lap as Laptop
    participant Pipe as Mapping pipeline (server)
    participant Studio as Map Studio (browser)
    participant Store as Map store
    Op->>Op: capture sessions (S1 per floor, stair bridges, lift lobbies, S2 later)
    Op->>Lap: copy session folders over USB
    Lap->>Lap: session validator HTML report (drops, blur, floor-label coverage)
    Lap->>Pipe: upload to $BELIEFNAV_DATA/sessions (Chrome Remote Desktop for now)
    Pipe->>Pipe: beliefnav-map all (keyframes ... localizability), resumable stages
    Pipe->>Store: draft version + QA report (fails loudly on thresholds)
    Studio->>Store: load draft
    Studio->>Studio: reviewer fixes places, objects, graph; adds hours and timetables
    Studio->>Store: publish: new version, client bundle, content hash
    Store-->>Pipe: online services reload the published version
```

Raw sessions stay in the laptop-side archive. They are deleted from the server once the map version built from them is checked (`docs/11 §2.6`).

---

## 10. Guidance states

The decision layer drives a small state machine that the UI renders. Every state has a distinct look, sound and screen-reader announcement (`UX.md`).

```mermaid
stateDiagram-v2
    [*] --> Locating
    Locating --> Ambiguous: hypotheses on several floors
    Locating --> Committed: certified commit
    Ambiguous --> Prompting: a camera prompt is worth it
    Ambiguous --> RobustGuide: common prefix of at least 4 m
    Prompting --> Ambiguous: view captured, belief updated
    RobustGuide --> Ambiguous: prefix walked
    Ambiguous --> Committed: certified commit
    Committed --> Realigning: correction above 1.5 m or 20 degrees
    Realigning --> Committed
    Committed --> Verifying: near the current candidate
    Verifying --> Committed: candidate failed, next one planned
    Verifying --> Arrived: candidate confirmed
    Committed --> Locating: tracking lost or lift ride
    Locating --> Degraded: server unreachable
    Degraded --> Locating: server back
    Arrived --> [*]
```

---

## 11. Configuration, logging and experiments

- **One config object per component** (`BeliefConfig`, `LocalizationConfig`, `NeedConfig`, `RoutingConfig`, `CaptureConfig`, and so on). No threshold appears anywhere else in the code. Defaults come from `docs/07`; tuned values are stored with the map version or the experiment. Field names carry their unit (`_m`, `_s`, `_deg`, ...).
- Python (`beliefnav_core.config`) defines every component's config; the phone-side ones are mirrored in Kotlin (`core-contracts`). Each config has a stable SHA-256 hash of a canonical text form that both languages produce byte for byte. All defaults and hashes are exported to `fixtures/config/defaults.json`, and tests on both sides check against it.
- **Every experiment logs** its full config, the map version, model hashes, prompt-template version, calibrator versions, git commit and machine. Each run gets an ID and an entry in `EXPERIMENTS.md`; raw outputs live under `$BELIEFNAV_DATA/experiments/<id>/`.
- **Server request log.** Every request and response (no images unless consented) with request ID, device, map version and timings.
- **Phone event log.** The section 7.4 format. In study mode it is complete and exportable; in user mode only anonymous counters are kept.

---

## 12. Deployment

### 12.1 Topology
```mermaid
flowchart LR
  subgraph Building["BMSCE block"]
    P[Phones]
  end
  subgraph Net["Network"]
    WF[Campus Wi-Fi<br/>BMS_Students]
    FW[Hyper-V firewall<br/>8443 from 10.100.0.0/16 only]
  end
  subgraph GPU["GPU server (college workstation, WSL2)"]
    API[FastAPI :8443<br/>online API + Studio API]
    V[vLLM 127.0.0.1:8000]
    MS[(Map store and data<br/>$BELIEFNAV_DATA)]
    J[Mapping jobs]
  end
  subgraph Dev["Dev laptops"]
    AS[Android Studio + adb]
    WEB[Browser: Map Studio]
  end
  P --- WF --- FW --- API
  WEB --- WF
  AS -. USB .- P
  API --- V
  API --- MS
  J --- MS
```

### 12.2 Machine-neutral contract
The server software does not care which machine it runs on, as long as it provides:
- Linux (native Ubuntu 24.04 preferred, or Ubuntu 24.04 in WSL2) with an NVIDIA GPU of at least 24 GB VRAM and a driver recent enough for the pinned CUDA wheels;
- `uv` with Python 3.12, a separate virtual environment for vLLM;
- `$BELIEFNAV_DATA` on a local Linux file system with enough free space (`SERVER_REQUIREMENTS.md`);
- membership in the tailnet, SSH by key, and the API port reachable only from the tailnet.

Step 5 writes the setup for the confirmed machine as a Claude Code skill (`/setup-server`) plus a read-only health check (`/server-health`). The server is a college workstation with an RTX PRO 4500 Blackwell 32 GB running the stack in Ubuntu 24.04 on WSL2 (D-0077, D-0080); its WSL-specific settings are kept in `docs/11 §2.4`.

### 12.3 Processes and ports
| Process | Port | Managed by |
|---|---|---|
| BeliefNav API (FastAPI, Uvicorn, TLS) | 8443, tailnet address only | systemd user service |
| vLLM | 127.0.0.1:8000 | systemd user service |
| Mapping jobs | none | CLI in tmux, one at a time |
| SSH | 22 (native) or 2222 (WSL) | system |

### 12.4 GPU memory and scheduling
All online models stay resident at once (`docs/11 §2.3`, estimated 12 to 21 GB on the 32 GB GPU). vLLM is capped with `--gpu-memory-utilization` (starting at 0.40). Mapping jobs stop the online services or run at night. On user-study days the GPU serves BeliefNav only.

### 12.5 Data paths and storage tiers
- `$BELIEFNAV_DATA` (default `~/bn-data`): `sessions/`, `maps/`, `datasets/`, `models/`, `hf_cache/` (`HF_HOME`), `experiments/`, `logs/`.
- Hot tier on the server: sessions being processed, the current and previous map versions, models and environments.
- Archive tier: an external disk on the laptop side keeps every raw session until the dataset release.

---

## 13. Security and privacy
- The server is reachable only from campus Wi-Fi: one Hyper-V firewall rule opens the API port (8443) to the Wi-Fi range, and everything else is blocked (D-0081). TLS on the API, with the certificate pinned in the app. Per-device API keys for phones, per-user accounts for Map Studio.
- No provider API keys anywhere, and none on the phone: every model runs on our server.
- Query images are processed in memory and **not stored**, unless study mode is on and the participant consented (D-0014).
- Logs are pseudonymized. Datasets are released only with faces and screens blurred, and only with the college's written permission.
- Secrets live in environment files outside git (`.env` is ignored; the pre-commit hook blocks key patterns). Details in `PRIVACY.md`.

---

## 14. Failure handling and degraded modes

| Failure | Detection | Behaviour |
|---|---|---|
| Server unreachable | 2 s timeout, 3 retries with backoff | Keep ARCore and the last committed alignment; "Offline" badge; text, Wi-Fi and motion cues only; queue the latest query and send it on reconnection; name search works from the bundle |
| Wrong-floor fix | Gates, mixture weights | The hypothesis is kept with low weight and never committed without evidence |
| ARCore tracking lost | `TrackingState` | Freeze AR content, "move slowly", inflate the filter noise, next query is COLD priority |
| Lift ride | Motion detector | Re-create hypotheses on served floors, one-tap floor question |
| Thermal headroom low | `PowerManager` thermal APIs | Lower OCR rate, then query rate, then turn off depth occlusion, then lower render resolution |
| Language model timeout | 8 s | Fall back to embedding retrieval with an uncalibrated top-5 list, clearly labelled |
| Empty candidate set | size 0 | Route to the help desk; ask to rephrase |
| Verification unsure | UNSURE | Keep the probability; ask "Is it open?" with one tap |
| Map version mismatch | HTTP 409 | Download the new bundle, then continue |

---

## 15. Performance budgets

| Item | Budget |
|---|---|
| Phone render loop | at least 30 fps on the Galaxy A56 |
| On-device OCR | at most 150 ms per call, at most 1 Hz |
| JPEG encode: routine VGA / high-res about 1080p | at most 15 ms / 50 ms |
| Camera-texture readback (on demand) | at most 30 ms, asynchronous |
| Upload per routine query | about 40 to 60 KB |
| Server localization | p50 150 ms, p95 300 ms |
| End-to-end fix latency | p50 400 ms, p95 800 ms |
| Need query | p50 2.5 s including the model |
| Battery | at most 20 percent per 30 min of guidance (reported) |
| App memory | under 1.5 GB |
| Client bundle | at most 25 MB |

---

## 16. Testing architecture

| Level | What | Where it runs | Gate |
|---|---|---|---|
| Unit | Frames (golden, both languages), EKF and gates, mixture spawn/merge/prune, information gain on toy maps, line-graph A* turn optimality, common prefix, conformal coverage simulator, DP against brute force for n up to 8, calibrators | Any laptop, CI | Every commit |
| Contract | Pydantic models against JSON Schemas; Kotlin parsers against the same schemas and example payloads | Any laptop, CI | Every commit |
| Integration | Synthetic two-floor building: end-to-end localization on golden queries with real models where small, need service with a stub model | Laptop or server, CI where possible | Every commit for the stub parts |
| Replay | Recorded or simulated event logs through the `replay` runner; belief trajectories compared with stored expectations | Laptop, CI on small logs | Every commit |
| Device | Mobile tests T1 to T10 (`docs/17 §6`), profiler runs | Phone + laptop | Step gates |
| Field | `docs/09` protocols in the building | Phone + server | Step gates |

CI (GitHub Actions) runs the style check, Python tests and Kotlin JVM tests on fixtures only. Nothing in CI needs the building, the phone or the GPU.

---

## 17. Observability and operations
- `tools/sysmon.sh` before heavy jobs (Gradle builds, model loads, mapping runs) and in every step summary.
- `/healthz` reports versions and model hashes. `/server-health` (Step 5) checks GPU, disk, services, tailnet path and certificates.
- Rerun.io for 3D debugging of maps, trajectories and beliefs.
- Structured JSON logs with request IDs on the server; event logs on the phone.

---

## 18. Technology stack

Exact versions are pinned in `versions.md` when each component is first used.

| Layer | Choice |
|---|---|
| Android app | Kotlin, Jetpack Compose with Material 3, Coroutines and Flow, ARCore SDK, OpenGL ES 3 (AR rendering), ML Kit Text Recognition v2, OkHttp, kotlinx.serialization, Room (logs), Android text-to-speech |
| Phone engine | Pure Kotlin/JVM modules, EJML or hand-written 4x4 math, JUnit 5 |
| Server | Python 3.12, uv, FastAPI, Uvicorn, Pydantic v2, pytest, ruff |
| Vision | PyTorch, hloc, LightGlue, ALIKED, MegaLoc, PoseLib, pycolmap / COLMAP 4.x, OpenCV, RoMa v2 (fallback) |
| Semantics | OWLv2 or Florence-2, SAM 2, SigLIP-2, monocular depth (Depth-Anything-V2 class), docTR |
| Language | vLLM serving one 4-bit Qwen-VL-class 7 to 8B model; bge-m3-class embeddings |
| Map Studio | React, TypeScript, Vite, Three.js, a small component library (decided in Step 8) |
| Data | Parquet/Arrow, HDF5, JSON, SQLite |
| Ops | systemd, Chrome Remote Desktop, tmux, GitHub Actions, Rerun.io |

---

## 19. Traceability

| Requirement group (`docs/04`) | Components | Steps |
|---|---|---|
| FR-CAP (capture) | `capture`, `ar`, session validator | 4, 6 |
| FR-MAP (mapping) | `server/mapping`, map store, Map Studio | 7, 8, 12 |
| FR-LOC (localization) | `ar`, `belief`, `server/localization` | 1, 2, 9, 10, 11 |
| FR-ACT (active disambiguation) | `active`, `decision`, AR renderer | 2, 11 |
| FR-NEED (needs) | `need` (app), `server/need`, VLM runtime | 3, 12 |
| FR-NAV (routing and guidance) | `routing`, `decision`, AR renderer | 2, 10, 11 |
| FR-AR (rendering) | `ar`, `app` | 4, 10, 11 |
| FR-VER (verification) | `need` (app), `server/verify` | 3, 12 |
| FR-STUDY (logging, replay) | `studylog`, `replay`, server request log | 2, 4, 14 |
| NFR-INT, NFR-COV (integrity, coverage) | calibration toolkit, `belief`, `server/need` | 2, 3, 11, 12, 13 |
| NFR-LAT, NFR-PERF, NFR-BAT, NFR-THERM | whole system | 4, 9, 10, 14 |
| NFR-PRIV, NFR-SEC | `api`, app settings, study mode | 5, 14 |
