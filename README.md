<p align="center">
  <img src="design/brand/logo-lockup.svg" alt="BeliefNav" width="420">
</p>

# BeliefNav

**Indoor AR navigation on a normal Android phone that knows when it is unsure.**

BeliefNav takes a person from "I need X" to a place in the building that really provides X. It keeps a calibrated belief over where the user is, including which floor, and over which places can satisfy the need. It shows a precise AR route only when the floor is certain, gives instructions that are correct on every likely floor when it is not, asks the user where to point the camera when that settles the doubt, and checks places on arrival. It needs no hardware in the building and no barometer.

Capstone project of BMS College of Engineering, Bangalore, Department of ISE. Team: Sumantha, Suchand C Achar, Srajan Bhat, Vishwas Reddy. Guide: Dr. H. S. Guruprasad.

> This repository is private. It contains unpublished research.

## Status
The system runs end to end on floors 5 and 6 of the PJ block at BMSCE (map `bmsce_pj_v7-85b60ff5`): the Android app, the GPU server with the localization and need services, the mapping pipeline and Map Studio. Steps 0 to 9 and 13 are done; Steps 10 to 12 close after the final campus visit on 2026-10-26; Steps 14 (hardening and accessibility review) and 15 (capstone deliverables and handover) remain. The plan ends at the capstone: no paper venue is chosen, so the paper, the prompt pilot, the user study and a public release are not planned (D-0219). The current state and the next action are always in `HANDOFF.md`; the steps and their days are in `STEPS.md`.

Measured so far (details in `EXPERIMENTS.md`):

| What | Result | Experiment |
|---|---|---|
| Localization on the published map | 93.8% of queries within 0.25 m and 2 deg, 119 ms median | E-13-01 |
| Wrong-floor commitments in field replays | 0 of 1,246 committed ticks (upper 95% bound 0.31%) | E-11-05 |
| Need search coverage at alpha 0.1 | 84.4% with sets of 6.4 places, below the 88 to 95% target | E-13-04 |
| Server and phone costs | 160 ms server median, 28 kB a query, 7.5% battery per 30 min | E-13-06 |

## Read first
| Document | What it is |
|---|---|
| [PROJECT.md](PROJECT.md) | The whole project explained: problem, idea, algorithms, contributions, evaluation |
| [PRODUCT.md](PRODUCT.md) | Customers, delivery, pricing and the MVP scope |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Stages, components, contracts, deployment, testing |
| [STEPS.md](STEPS.md) | The plan, step by step, with outcomes, reviews and the days each took |
| [DECISIONS.md](DECISIONS.md) | Every decision, plan change and step report |
| [HANDOFF.md](HANDOFF.md) | Where the work stands now |
| [EXPERIMENTS.md](EXPERIMENTS.md) | Every experiment with its setup and result |
| [UX.md](UX.md) | Screens, modes, brand and writing for the interface |
| [docs/specs/](docs/specs/README.md) | Detailed specifications |
| [docs/notes/](docs/notes/) | Teaching notes per step, for reviews and the viva |
| [report/](report/README.md) | The final capstone report (LaTeX) |

## Repository layout
```
apps/android/      Android app (visitor and map-maker flavours), pure Kotlin/JVM engine modules, replay runner
apps/map-studio/   Map Studio web app: review, edit and publish maps
server/            Python: API, mapping pipeline, need engine, simulator, evaluation, shared core, deploy scripts
schemas/           API, map bundle, belief, capture, event-log and study schemas
fixtures/          Synthetic building and golden test data
tools/             Hooks, style and report checks, system monitor, phone and server helpers
design/            Brand assets and design tokens
docs/              Specification set and teaching notes
study/formative/   Formative study instruments
report/            Final capstone report
paper/             IEEE paper draft (not in the current plan, D-0219)
```

## Getting started (any teammate)
```bash
git clone git@github.com:sumanthd032/Belief-Nav.git
cd Belief-Nav
tools/install-hooks.sh      # once per clone: commit rules and style checks
tools/sysmon.sh             # check the machine before heavy work
```
Tests (commands for the server, the phone and the mapping runs are in `CLAUDE.md`):
```bash
cd server && uv run pytest                 # Python
cd apps/android && ./gradlew check         # Kotlin tests and ktlint (Android Studio JBR as JAVA_HOME)
python3 tools/check_text.py --all          # writing style
```
Then open Claude Code in the repository and say: "Read HANDOFF.md and continue."

## Rules in short
Conventional Commits, a commit after every finished sub-task, no co-author lines, no em dashes or emoji, tests before "done", every probability calibrated, no data or secrets in git. Full rules: [CLAUDE.md](CLAUDE.md).
