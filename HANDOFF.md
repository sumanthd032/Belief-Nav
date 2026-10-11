# Handoff

**To continue in a new Claude Code session:** open Claude Code in this repository and say **"Read HANDOFF.md and continue."** `CLAUDE.md` loads the rules automatically.

Last updated: 2026-10-11 (Step 3 closed)

---

## 1. Where we are
| Item | State |
|---|---|
| Current step | None in progress. Steps 1 to 3 closed in the autonomous run (D-0041) |
| Next step | **Step 4: Android app foundation, design system and capture mode**, to start with `/step-start 4` (pause point, D-0029) |
| Steps done | Step 0 (D-0030), Step 1 (D-0043), Step 2 (D-0051), Step 3 (D-0058) |
| Repository | `~/Projects/Belief-Nav`, GitHub `sumanthd032/Belief-Nav` (private) |
| Research archive | `~/Projects/Capstone-Project`, GitHub `sumanthd032/BeliefNav-research` (private, read-only) |

## 2. What exists now
- Documents: `PROJECT.md`, `ARCHITECTURE.md`, `STEPS.md`, `DECISIONS.md` (D-0001 to D-0059), `UX.md`, `EXPERIMENTS.md` (E-02-01 to E-03-06), `PRIVACY.md`, `THIRD_PARTY.md`, `SERVER_REQUIREMENTS.md`, `versions.md`, `README.md`, `CLAUDE.md`; teaching notes `docs/notes/step-01.md` to `step-03.md`.
- Specs: `docs/specs/` (docs/02 to docs/17 except 14, whose decisions are in `DECISIONS.md`).
- Kotlin (`apps/android`, pure JVM, D-0023): `core-contracts`, `core-frames`, `core-map`, `belief`, `routing`, `active`, `decision`, `replay` (the phone engine and its replay runner).
- Python (`server`, uv workspace): `beliefnav_core` (frames, schemas, configs, calibration), `beliefnav_sim` (synthetic PJ buildings, session simulator, need world), `beliefnav_eval` (Step 2 and 3 evaluations), `beliefnav_need` (the need engine), `beliefnav_api` (FastAPI `/v1/need`, `/v1/verify`, `/healthz`).
- Contracts and fixtures: `schemas/` (JSON Schemas 1.1.0 and `api/v1/openapi.json`), `fixtures/` (frames, configs, payloads, buildings, event logs).
- Reports: `server/eval/reports/step02.md`, `step03.md`, `step03_llm.md`; raw outputs in `~/bn-data/experiments/`.
- Tooling and CI: `tools/` (style check, hooks, sysmon), `.github/workflows/ci.yml` (style, commit messages, Python and Kotlin suites).

## 3. Next action
**Next action:** the team starts Step 4 with `/step-start 4`. Step 4 needs the phone over USB, Android Studio, and the team's answers at step start.

Notes from the autonomous run (D-0041):
- Long CPU runs on the laptop reach 93 to 95 C on one core. Run them through `tools/thermal-guard.sh` (pauses at 90 C), keep the lid open, and use the charger.
- The optional `llm` group (PyTorch CPU, transformers) is installed in `server/.venv`; the two development models are in `~/.cache/huggingface` (1.4 GB). Run CPU-model scripts with `HF_HUB_OFFLINE=1 uv run --group llm ...`.

## 4. Open questions for the team
| Question | Why it matters | Needed by |
|---|---|---|
| Capstone review and submission dates (the team will decide as the work moves on) | The plan may need an earlier demonstration (`STEPS.md`, Calendar) | When known |
| Which GPU server (college machine or the A5000 workstation)? | Step 5 sets it up | Step 5 |
| NeedQA size: grow to about 3,000 needs from more writers, or keep 800 to 1,200 and use pooled thresholds for small classes (D-0059) | Stable per-class coverage needs about 300 calibration needs per class | Step 13 planning |
| Ten to twenty real need phrasings from the team (optional) | A sanity check of the prompt templates before Step 5 | Step 5 |
| PJ block facts: do floors 4 and 6 look like 5 and reuse names? Ground-floor label, lifts, staircases, corridor shape, sparse-sign areas (D-0042, D-0052) | The simulation assumes them; Step 6 needs them | Step 6 |

Answered on 2026-10-11: Kotlin package root `org.beliefnav` (D-0034); pushes in Step 1 (D-0035); logo approved (D-0025); teammates' GitHub access not needed for now; phone is the 8 GB RAM, 256 GB storage variant; one Claude Code session at a time (D-0031); teaching notes per step (D-0032). Still open from Claude's suggestions: the early look-alike photo test.

## 5. Building facts (from the team, D-0042)
- Target building: **PJ block**, 7 floors. ISE department on the **5th floor**: classrooms CR 501 to CR 510, labs LAB 1 to LAB 5, lecturers' cabins with names in the middle.
- Not known yet: whether floors 4 and 6 look the same and reuse names, the ground-floor label, the number of lifts and staircases, the corridor shape. The simulation assumes ground floor 0, one lift, two staircases, a straight corridor.

## 6. Machine facts (verified)
- Laptop: Fedora 44, Ryzen 7 7735HS (16 threads), 12 GB RAM (about 7 GB usually free), 8 GB swap, about 285 GB free disk. Installed: git 2.56, gh 2.97 (logged in as sumanthd032), uv 0.12.21, Node 22.23, Docker 29.9, ImageMagick 7.1. Android Studio 2026.2.1 installed in `~/.local/opt/android-studio`. Android SDK installed by the first-run wizard in `~/Android/Sdk` (4.2 GB: platform android-37.0, build-tools 36.0.0, platform-tools). The downloaded tarball (1.5 GB) is still in `~/Downloads` and can be deleted. System Java is 27-ea (not used for builds). `~/.zshrc` has zoxide initialised last (backup `~/.zshrc.bak-2026-10-11`).
- Phone: Samsung Galaxy A56 5G, 8 GB RAM, 256 GB storage, ARCore with Depth API, no barometer. In the team's hands.
- GPU server: not confirmed (D-0026).

## 7. Working rules in one paragraph
Pause only at the start and close of each step (D-0029). Ask for anything that is the team's decision. Commit after every finished sub-task with a Conventional Commit and no co-author lines. No em dashes or emoji anywhere. Check `tools/sysmon.sh` before heavy work. Keep this file current whenever a session might end.
