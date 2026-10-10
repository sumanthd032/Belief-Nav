<p align="center">
  <img src="design/brand/logo-lockup.svg" alt="BeliefNav" width="420">
</p>

# BeliefNav

**Indoor AR navigation on a normal Android phone that knows when it is unsure.**

BeliefNav takes a person from "I need X" to a place in the building that really provides X. It keeps a calibrated belief over where the user is, including which floor, and over which places can satisfy the need. It shows a precise AR route only when the floor is certain, gives instructions that are correct on every likely floor when it is not, asks the user where to point the camera when that settles the doubt, and checks places on arrival. It needs no hardware in the building and no barometer.

Capstone project of BMS College of Engineering, Bangalore, Department of ISE. Team: Sumantha, Suchand C Achar, Srajan Bhat, Vishwas Reddy. Guide: Dr. H. S. Guruprasad.

> This repository is private. It contains unpublished research.

## Status
Implementation is organised in Step 0 plus fifteen steps (`STEPS.md`). The current state and the next action are always in `HANDOFF.md`.

## Read first
| Document | What it is |
|---|---|
| [PROJECT.md](PROJECT.md) | The whole project explained: problem, idea, algorithms, contributions, evaluation |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Stages, components, contracts, deployment, testing |
| [STEPS.md](STEPS.md) | The plan, step by step, with outcomes and reviews |
| [DECISIONS.md](DECISIONS.md) | Every decision, plan change and step report |
| [HANDOFF.md](HANDOFF.md) | Where the work stands now |
| [UX.md](UX.md) | Screens, modes, brand and writing for the interface |
| [docs/specs/](docs/specs/README.md) | Detailed specifications |

## Repository layout
```
apps/android/      Kotlin app and pure Kotlin/JVM engine modules (from Step 1)
apps/map-studio/   Map Studio web app (from Step 8)
server/            Python services, mapping pipeline, simulator, evaluation (from Step 1)
schemas/           API, bundle and event-log schemas (from Step 1)
fixtures/          Synthetic building and golden tests (from Step 1)
tools/             Hooks, style checker, system monitor
design/brand/      Logo and brand assets
docs/specs/        Specification set
```

## Getting started (any teammate)
```bash
git clone git@github.com:sumanthd032/Belief-Nav.git
cd Belief-Nav
tools/install-hooks.sh      # once per clone: commit rules and style checks
tools/sysmon.sh             # check the machine before heavy work
```
Then open Claude Code in the repository and say: "Read HANDOFF.md and continue."

## Rules in short
Conventional Commits, a commit after every finished sub-task, no co-author lines, no em dashes or emoji, tests before "done", every probability calibrated, no data or secrets in git. Full rules: [CLAUDE.md](CLAUDE.md).
