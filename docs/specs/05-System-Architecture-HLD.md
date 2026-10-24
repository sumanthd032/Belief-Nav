# 05: System Architecture (High-Level Design)

**System:** BeliefNav, a hybrid vision-based indoor localization and need-aware AR navigation framework.
**Deployment target:** BMSCE multi-floor academic block. One Samsung Galaxy A56 (ARCore + Depth API, no barometer) per user. One edge GPU server (college workstation on the BMSCE campus, NVIDIA RTX PRO 4500 Blackwell 32 GB, server stack in WSL2).

Diagrams are Mermaid and render on GitHub, GitLab and most Markdown viewers.

---

## 1. Architecture principles

1. **One tracker on the phone.** ARCore is the only on-device VIO. Everything else *corrects* ARCore; nothing competes with it for the camera, CPU or IMU.
2. **Heavy vision and language on the edge.** Retrieval, matching, PnP, OCR at mapping time, scene-graph building, LLM/VLM inference: all on the GPU server. The phone does what must be real-time and local: tracking, rendering, OCR at query time, belief filtering, decisions.
3. **Probabilities, not point estimates.** Localization is a belief (a Gaussian mixture with a floor variable). The need is a calibrated candidate set. Both are explicit, and the decision layer acts on them.
4. **Graceful degradation.** Every cue (text, Wi-Fi, motion, server fixes, LLM) is optional at run time. The system declares its state ("uncertain", "re-aligning") instead of showing wrong arrows.
5. **Reproducibility.** Every map, model and calibrator is versioned and hashed. Every session can be replayed (ARCore Recording API plus a server request log) for offline experiments.
6. **Zero building-installed hardware.** No beacons, markers or tags in the deployed system. AprilTags are used *only* to measure ground truth during evaluation.

---

## 2. System context

```mermaid
flowchart LR
    U([Visitor / student\nwith Galaxy A56]) -- "need (text/voice), camera, motion" --> APP[BeliefNav Android app]
    APP -- "relocalize, need, verify (HTTPS over campus Wi-Fi)" --> SRV[BeliefNav edge server\nRTX PRO 4500]
    OP([Map operator]) -- "scan sessions + floor/lift taps" --> CAP[Capture mode of the app]
    CAP -- "session uploads" --> MAPP[Mapping pipeline on server]
    ADM([Building admin / dept office]) -- "hours, timetables, POI edits" --> WEB[Verification & knowledge web tool]
    WEB --> MAPP
    MAPP -- "server map store + client bundle (.bnav)" --> SRV
    SRV -- "bundle download" --> APP
    RES([Researchers]) -- "experiments, logs, datasets" --> SRV
```

---

## 3. Component architecture

```mermaid
flowchart TB
  subgraph Phone["Android app (Kotlin), Samsung Galaxy A56"]
    direction TB
    ARS[ARCore Session\nVIO 30 Hz, Depth API, CPU images]
    FS[Frame Scheduler\nring buffer of (image, T_A←C, intrinsics, t)]
    OCR[On-device OCR\nML Kit Text v2]
    MOT[Motion Event Detector\nstairs / lift / tracking loss]
    WIFI[Wi-Fi Scanner\n≤4 scans / 2 min]
    BEL[Belief Filter\n4-DoF Gaussian mixture + floor]
    ACT[Active Disambiguator\ninformation-gain prompts]
    RP[Route Planner\nturn-aware A* on line graph]
    POL[Dual-Belief Decision Layer\nguide / disambiguate / verify / ask]
    GUI[Guidance & AR Renderer\nOpenGL ES 3, occlusion, uncertainty cues]
    NUI[Need UI\ntext / speech, clarifications]
    VER[Verification Controller]
    LOG[Study Logger + Replay]
    ARS --> FS --> OCR
    ARS --> MOT
    FS -->|query frames| NET
    OCR --> BEL
    MOT --> BEL
    WIFI --> BEL
    BEL --> POL
    ACT --> POL
    RP --> POL
    POL --> GUI
    NUI --> NET
    VER --> NET
    NET[Network Client\nOkHttp + retries + map-version pinning]
    NET --> BEL
  end

  subgraph Server["Edge server (Python/FastAPI), RTX PRO 4500 32 GB"]
    direction TB
    API[API Gateway\nFastAPI, auth, rate limits]
    LOC[Localization Service\nVPR retrieval → place clustering → LightGlue → gravity-checked PnP → calibrated hypotheses]
    NEED[Need Service\nexpansion → retrieval → LLM scoring → conformal set → expected-cost plan]
    VSV[Verification Service\nVLM yes/no + OCR]
    MS[(Map Store\nSfM, features, scene graph, nav graph,\nlocalizability, calibrators)]
    MPL[Mapping Pipeline\nbatch jobs]
    LLM[[Local VLM runtime\nvLLM: one Qwen-VL-class 7-8B, 4-bit\nlanguage + vision]]
    API --> LOC --> MS
    API --> NEED --> MS
    NEED --> LLM
    API --> VSV --> LLM
    MPL --> MS
  end

  NET <-->|HTTPS JSON + JPEG| API
```

### 3.1 Responsibilities (summary; details in docs/06)

| Component | Responsibility | Runs on |
|---|---|---|
| ARCore Session | VIO tracking, gravity, intrinsics, depth, CPU images | Phone |
| Frame Scheduler | Buffers frames with timestamped poses. Selects query frames (cold start, uncertainty, periodic, post-transition, active prompt) | Phone |
| On-device OCR | Reads room codes/signs at 1-2 Hz on recent frames | Phone |
| Motion Event Detector | Detects stair climbs (ARCore Δy plus step cadence), lift rides (acceleration profile, tracking loss) and long tracking pauses | Phone |
| Belief Filter | Gaussian-mixture 4-DoF alignment with floor variable. Gravity and Mahalanobis gating. Text/Wi-Fi/motion evidence. Integrity state | Phone |
| Active Disambiguator | Expected-information-gain over heading actions, using view signatures from the bundle | Phone |
| Route Planner | Turn-aware, accessibility- and reliability-aware A* on the nav-graph line graph | Phone |
| Decision Layer | The policy table of docs/07 §8 | Phone |
| Guidance & AR Renderer | Path ribbon, turn arrows, distance labels, robust-prefix cues, off-screen prompts, occlusion via ARCore Depth, rate-limited map corrections | Phone |
| Localization Service | Returns up to 5 calibrated pose hypotheses from different places/floors | Server |
| Need Service | Conformal candidate set, satisfaction probabilities, expected-cost visit order, clarifying questions | Server |
| Verification Service | Answers "is this place open / is the object present and working?" for a frame | Server |
| Mapping Pipeline | docs/08: sessions → maps → bundles | Server (batch) |
| Map Store | Versioned maps, calibrators, bundles | Server disk |

---

## 4. Key runtime flows

### 4.1 Cold start and continuous localization

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant App as App (ARCore + Belief)
    participant Srv as Localization Service
    User->>App: Opens app (bundle already cached)
    App->>App: ARCore starts tracking (gravity known)
    App->>User: "Point camera along the corridor"
    loop until committed
        App->>Srv: POST /v1/localize (JPEG, intrinsics, T_A←C(t), gravity, OCR strings, Wi-Fi?)
        Srv-->>App: ≤5 hypotheses {T_M←C, Σ, floor, place, π}
        App->>App: gravity gate → Mahalanobis gate → GMF update (+ text/Wi-Fi/motion)
        alt belief ambiguous and IG high
            App->>User: Active prompt ("Point at the sign on your left")
        else common route prefix exists
            App->>User: Robust prefix cue ("Walk straight ~15 m")
        end
    end
    App->>User: World-locked AR route (committed)
    loop while navigating
        App->>Srv: periodic / event-driven relocalization (~0.3-1 Hz)
        Srv-->>App: hypotheses → filter update → rate-limited AR correction
    end
```

### 4.2 Need → plan → verify

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant App
    participant Need as Need Service
    participant LLM as Local LLM/VLM
    User->>App: "I need to print my assignment"
    App->>Need: POST /v1/need {text, time, belief summary, constraints}
    Need->>LLM: expand needs → affordances
    Need->>Need: dense retrieval (top-40 nodes)
    Need->>LLM: batched yes/no scoring (log-probs)
    Need->>Need: calibrate → conformal set C(q) → availability → DP order
    alt |C(q)| > K_max
        Need-->>App: clarifying question
        User->>App: answer
        App->>Need: POST /v1/need (refined)
    end
    Need-->>App: {set, p_c, explanations, order, expected cost}
    App->>User: "Library printer (82%), Xerox counter (closes 5 pm)…"  + route
    User->>App: walks; arrives near candidate 1
    App->>Need: POST /v1/verify {frame, candidate, question}
    Need->>LLM: VLM yes/no
    Need-->>App: p_yes
    alt verified
        App->>User: "You have arrived. The printer is here"
    else failed
        App->>App: Bayes update → re-solve DP → reroute to next candidate
    end
```

### 4.3 Floor transition (no barometer)

```mermaid
sequenceDiagram
    participant App
    participant User
    participant Srv
    App->>App: Motion detector: lift-ride profile + tracking loss
    App->>App: Belief → components on all floors served by this lift
    App->>User: one-tap "Which floor did you exit at?" (optional)
    App->>Srv: priority relocalization at lift lobby
    Srv-->>App: hypotheses (lobbies may look identical)
    App->>App: text evidence (lobby floor signs) + Wi-Fi + user tap → commit
```

---

## 5. Deployment architecture

```mermaid
flowchart LR
  subgraph Building["BMSCE block"]
    P1[Galaxy A56 #1..n]
  end
  subgraph Net["Network"]
    WF[Campus Wi-Fi\nBMS_Students]
    FW[Hyper-V firewall\n8443 from 10.100.0.0/16 only]
  end
  subgraph Lab["College workstation (Windows 11 Pro for Workstations)"]
    GPU[Workstation\nRTX PRO 4500 Blackwell 32 GB\n64 GB RAM\nUbuntu 24.04 on WSL2]
    subgraph Svc["Docker / uv services"]
      A[FastAPI API :8443]
      V[vLLM :8000\nVLM: language + vision]
      M[(Map store)]
      J[Mapping jobs\nCLI / queue]
    end
  end
  P1 --- WF --- FW --- GPU
  GPU --- Svc
```

- **Connectivity.** The phone on campus Wi-Fi calls the workstation's campus address (`https://10.127.10.230:8443`) directly; the college routes the Wi-Fi to the lab network, and one Hyper-V firewall rule opens the API port to the Wi-Fi range only (D-0081). Round trip from the 5th floor of the PJ block: 3 to 9 ms median (E-05-09, P0.4). Every floor, stairwell and lift lobby is mapped in T5 (docs/17). Off campus and on mobile data the server is not reachable.
- **Offline behaviour.**
  - Without the server, the app keeps ARCore tracking and the last committed alignment, and falls back to text/Wi-Fi/motion evidence, labelled as degraded.
  - Name search works offline (`poi_public.json`); need search requires the server.
- **Security.** Per-device API key (X-API-Key), TLS, server-side LLM only (no provider keys on the phone). Query images are processed in memory and **not stored**, except in study mode with explicit consent.

---

## 6. Technology stack (decisions)

| Layer | Choice | Why |
|---|---|---|
| Android app | Kotlin, Jetpack Compose, Coroutines/Flow, ARCore SDK (latest), OpenGL ES 3 for AR rendering (the app's own renderer), ML Kit Text Recognition v2 (bundled), OkHttp + kotlinx.serialization, Room (logs) | Native ARCore access, one owner of the camera for rendering and queries, offline OCR |
| Server API | Python 3.11/3.12, `uv`, FastAPI + Uvicorn, Pydantic v2 | Simple, typed, async |
| Vision | PyTorch (CUDA 13 build for Blackwell), hloc, LightGlue + ALIKED/SuperPoint, MegaLoc (or SALAD/BoQ), PoseLib (gravity-checked PnP, LO-RANSAC), pycolmap / COLMAP 4.x | Current best practice for learned-feature localization |
| Semantics | Open-vocab detector (OWLv2 / Florence-2: Apache-2.0 / MIT), SAM 2, SigLIP-2/CLIP, Depth-Anything-V2-metric / MoGe-class monocular depth, docTR OCR (or PaddleOCR) | Open-source, runs on one GPU |
| Language | vLLM serving one open VLM (Qwen-VL class, 7-8B, 4-bit or FP8) for language scoring (log-probs) and vision (D-0016); multilingual embedding model (bge-m3 class) | Local, free, exact log-probs for conformal scoring; fits the 32 GB GPU with the vision models |
| Data | Parquet/Arrow, HDF5, JSON; SQLite for experiment metadata | Simple, reproducible |
| Visualization | Rerun.io (3D maps, trajectories, beliefs), web verification tool (React + TypeScript + Three.js) | Fast debugging |
| Ops | WSL2 (Ubuntu 24.04), Docker (optional), systemd user services, Chrome Remote Desktop, GitHub Actions (unit tests on fixtures) | Reproducibility |

Exact versions are pinned in `versions.md` during Phase P0 (platform notes in docs/11 §2.4-2.5).

---

## 7. Requirement traceability (summary)

| Requirement group (docs/04) | Satisfied by |
|---|---|
| FR-MAP (mapping) | Capture mode, Mapping Pipeline, Map Store, web tool |
| FR-LOC (localization, aliasing) | Frame Scheduler, Localization Service, Belief Filter, Motion/Text/Wi-Fi evidence |
| FR-ACT (active disambiguation) | Active Disambiguator, Decision Layer, AR Renderer |
| FR-NEED (need understanding) | Need UI, Need Service, LLM runtime |
| FR-NAV (routing & guidance) | Route Planner, Decision Layer, AR Renderer |
| FR-VER (verification) | Verification Controller, Verification Service |
| FR-EVAL (study & logging) | Study Logger, replay, server request log |
| NFR-LAT, NFR-INT, NFR-COV, NFR-PRIV, NFR-BAT | §5 deployment, docs/06 performance budgets, docs/07 calibration |
