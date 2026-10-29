<p align="center">
  <img src="design/brand/logo-lockup.svg" alt="BeliefNav" width="420">
</p>

<p align="center"><b>Indoor AR navigation on an ordinary Android phone that knows when it is unsure.</b></p>

<p align="center">
  <img src="paper/figures/live_turn.jpg" alt="Live AR guidance in a corridor: a teal route ribbon on the floor" width="230">
  <img src="paper/figures/live_approach.jpg" alt="Approaching the destination with the AR route" width="230">
  <img src="paper/figures/studio_3d_floor5.png" alt="Map Studio: the 3D map of one floor with its navigation graph" width="330">
</p>

GPS stops at the building door. BeliefNav takes a visitor from "I need X" to a door inside the building that really provides X, using only the phone's camera and a 3D map made from one phone walk per floor. There is no hardware to install in the building, and the phone needs no barometer.

Capstone project of the Department of Information Science and Engineering, BMS College of Engineering, Bengaluru. Team: Sumantha, Suchand C Achar, Srajan Bhat, Vishwas Reddy. Guide: Dr. H. S. Guruprasad.

## The problem
Camera localization works well until floors look alike. In the case-study building (the PJ block at BMSCE), floors 4 to 6 share one plan, so the same corridor looks identical one storey up or down. A standard localizer placed against floors 5 and 6 put **9.3%** of its fixes on the wrong floor and **32.2%** in the wrong place on the right floor, while looking confident. For AR guidance a confident wrong answer is worse than no answer: the arrows point the wrong way.

## How it works
BeliefNav keeps two beliefs and acts on both.

- **Where am I?** The phone keeps up to six hypotheses, each with a floor, a place and an alignment between ARCore's tracking frame and the map. Server fixes come with a calibrated probability of being right; room plates read on the phone, Wi-Fi and stair or lift motion add evidence. The phone draws world-locked AR arrows only when one hypothesis passes a threshold chosen to keep confident errors rare.
- **While unsure,** it gives the part of the route that is correct under every live hypothesis ("walk straight about 15 m"), and asks the user to point the camera where the answer would settle the doubt, for example at a room plate that reads differently on the two floors.
- **Where can my need be met?** A vision-language model turns a free-form need into scored candidate places. A conformal procedure returns a set that holds a right place with a chosen probability, and the places are visited in the order that minimises the expected walk. At each door the camera checks the place (a "Closed" sign, an empty counter) and the plan is solved again if it fails.

```mermaid
flowchart LR
  subgraph Offline["Map the building once"]
    C[Phone walk per floor] --> B[3D map on the GPU] --> R[Review in Map Studio] --> P[Publish a map version]
  end
  P --> S[(Map store)]
  S -- small bundle --> Phone
  S -- map and index --> Server
  subgraph Phone["Phone app"]
    A[ARCore tracking] --> BL[Belief over floor and place] --> D[Decision: commit or ask] --> AR[AR route and voice]
  end
  subgraph Server["GPU server"]
    L[Localization] --- N[Need service] --- V[Arrival check]
  end
  Phone <-- HTTPS --> Server
```

The phone does everything that must be immediate: tracking, text reading, the belief, the decisions and the AR route. The server does the heavy work: image retrieval and matching (MegaLoc, ALIKED, LightGlue, PnP) and the language and vision model (Qwen3-VL 8B on vLLM), all on one GPU.

## Results
Measured on floors 5 and 6 of the PJ block with a Samsung Galaxy A56 and an RTX PRO 4500 server. Each row names its experiment in [EXPERIMENTS.md](EXPERIMENTS.md).

| What | Result | Experiment |
|---|---|---|
| Queries placed in the wrong spot, equally built maps, 129 held-out queries | 0, against 14.1% (NetVLAD with SuperPoint) and 2.9% (SALAD with SuperPoint) | E-13-01 |
| Server time per query, same comparison | 131 ms median, against 1,881 and 549 ms | E-13-01 |
| Accuracy on the published map | 93.8% within 0.25 m and 2 degrees, 98.4% within 1 m and 10 degrees | E-13-01 |
| Committed on the wrong floor, recorded field walks | 0 of 1,246 committed decision steps (95% upper bound 0.31%) | E-11-05 |
| Committed in the wrong place, recorded walks | 2.33% for the full belief, against 5.12% for a single-hypothesis tracker | E-13-05 |
| Need coverage at alpha 0.1 (target 90%) | 84.4%; one clarifying question cuts the set from 6.4 to 4.4 places | E-13-04 |
| On the phone | 30 fps over 32 minutes without heating; camera frame to prompt 82 to 87 ms; 7.5% battery per 30 minutes | E-10-13, E-11-02, E-13-06 |
| Live guidance on campus | 15 guided runs on two days; largest jump of the drawn route 0.125 m | E-10-14, E-10-16 |

**Limits.** In one live run the belief committed to floor 6 while the tester stood on floor 5 (13 of 755 committed steps on the second day): repeated weak answers from one view were counted as independent evidence. Need coverage stays below its target because the thresholds were fitted on a simulated building; a refit on the building's own needs is in place. The need labels were checked automatically, not by people. Need search serves one building per server.

## Repository layout
```
apps/android/      Android app (visitor and map-maker flavours), pure Kotlin/JVM engine modules, replay runner
apps/map-studio/   Map Studio web app: review, edit and publish maps
server/            Python: API, mapping pipeline, need engine, simulator, evaluation, shared core, deploy scripts
schemas/           API, map bundle, belief, capture, event-log and study schemas
fixtures/          Synthetic building and golden test data
tools/             Hooks, style and report checks, system monitor, phone and server helpers
design/            Brand assets and design tokens
docs/specs/        Specification set
docs/runbooks/     Operating runbooks
study/formative/   Formative study instruments
report/            Capstone report (LaTeX)
paper/             IEEE paper draft (LaTeX)
```

## Getting started
You need [uv](https://docs.astral.sh/uv/) for Python, Android Studio (its bundled JBR is the JDK for Gradle) for the app, and Node.js 22 for Map Studio. The online services need an NVIDIA GPU; see [SERVER_REQUIREMENTS.md](SERVER_REQUIREMENTS.md).

```bash
git clone https://github.com/sumanthd032/Belief-Nav.git
cd Belief-Nav
tools/install-hooks.sh                     # commit and style checks, once per clone
cd server && uv run pytest                 # Python tests
cd apps/android && ./gradlew check         # Kotlin tests and ktlint (JAVA_HOME = Android Studio's JBR)
cd apps/map-studio && npm ci && npm test   # Map Studio tests
python3 tools/check_text.py --all          # writing style
```

Tests never need the building, the phone or the GPU: they run on fixtures and recorded logs. Commands for the server, the phone, the mapping pipeline and the evaluation are in [CONTRIBUTING.md](CONTRIBUTING.md). To map a new building, follow [docs/runbooks/new-building.md](docs/runbooks/new-building.md).

## Documentation
| Document | What it is |
|---|---|
| [PROJECT.md](PROJECT.md) | The whole project in plain words: problem, idea, algorithms, evaluation, limits |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Stages, components, contracts, deployment and testing |
| [PRODUCT.md](PRODUCT.md) | Customers, delivery, pricing and the MVP scope |
| [EXPERIMENTS.md](EXPERIMENTS.md) | Every experiment with its setup and result |
| [docs/specs/](docs/specs/README.md) | Detailed specifications |
| [report/](report/README.md) | The capstone report |
| [PRIVACY.md](PRIVACY.md) | What data is kept, where, and for how long |
| [THIRD_PARTY.md](THIRD_PARTY.md) | Every library, model and dataset with its licence |
| [versions.md](versions.md) | Pinned versions and model hashes |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Rules for code, style, commits, and the command reference |

## Licence
No licence has been chosen yet, so all rights are reserved. Third-party components keep their own licences, listed in [THIRD_PARTY.md](THIRD_PARTY.md).
