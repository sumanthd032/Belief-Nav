# Handoff

**To continue in a new Claude Code session:** open Claude Code in this repository and say **"Read HANDOFF.md and continue."** `CLAUDE.md` loads the rules automatically.

Last updated: 2026-10-11 (Step 3 closed)

---

## 1. Where we are
| Item | State |
|---|---|
| Current step | **Step 4: Android app foundation, design system and capture mode**, in progress since 2026-10-11 |
| Next step | Step 5 (GPU server), once the team confirms the machine (D-0026) |
| Steps done | Step 0 (D-0030), Step 1 (D-0043), Step 2 (D-0051), Step 3 (D-0058) |
| Repository | `~/Projects/Belief-Nav`, GitHub `sumanthd032/Belief-Nav` (private) |
| Research archive | `~/Projects/Capstone-Project`, GitHub `sumanthd032/BeliefNav-research` (private, read-only) |

## 2. What exists now
- Documents: `PROJECT.md`, `ARCHITECTURE.md`, `STEPS.md`, `DECISIONS.md` (D-0001 to D-0068), `UX.md`, `EXPERIMENTS.md` (E-02-01 to E-03-06), `PRIVACY.md`, `THIRD_PARTY.md`, `SERVER_REQUIREMENTS.md`, `versions.md`, `README.md`, `CLAUDE.md`; teaching notes `docs/notes/step-01.md` to `step-03.md`.
- Specs: `docs/specs/` (docs/02 to docs/17 except 14, whose decisions are in `DECISIONS.md`).
- Kotlin (`apps/android`, pure JVM, D-0023): `core-contracts`, `core-frames`, `core-map`, `belief`, `routing`, `active`, `decision`, `replay` (the phone engine and its replay runner).
- Python (`server`, uv workspace): `beliefnav_core` (frames, schemas, configs, calibration), `beliefnav_sim` (synthetic PJ buildings, session simulator, need world), `beliefnav_eval` (Step 2 and 3 evaluations), `beliefnav_need` (the need engine), `beliefnav_api` (FastAPI `/v1/need`, `/v1/verify`, `/healthz`).
- Contracts and fixtures: `schemas/` (JSON Schemas 1.1.0 and `api/v1/openapi.json`), `fixtures/` (frames, configs, payloads, buildings, event logs).
- Reports: `server/eval/reports/step02.md`, `step03.md`, `step03_llm.md`; raw outputs in `~/bn-data/experiments/`.
- Tooling and CI: `tools/` (style check, hooks, sysmon), `.github/workflows/ci.yml` (style, commit messages, Python and Kotlin suites).

## 3. Next action
**Next action:** Step 4 waits for the walking tests at college (the team, D-0065): T1 soak 30 min unplugged, T3 door plates, T7 phone-down and T8 stairs and lift as capture sessions, and one 30-minute mapping-style capture. Then copy reports and sessions (`tools/pull-device-reports.sh`, `tools/pull-sessions.sh`), analyse, and close Step 4. Done at home: T2, T4, T9 pass; accessibility 9 of 9 at both text sizes; 5-minute soak check (E-04-05).

### Step 4 plan
| Sub-task | Produces | State |
|---|---|---|
| S4.1 Tooling | Gradle memory limits, `app` module, phone over USB (D-0067) | done |
| S4.2 App skeleton | Compose and Material 3, `design/tokens.json` to Kotlin themes, string resources, navigation, settings | done |
| S4.3 Screens on mock data | every screen and guidance state, fake server and scripted walk driving the real engine (D-0068) | done |
| S4.4 Accessibility | spoken guidance, earcons and haptics, on-device voice input, Accessibility Test Framework on every screen in three themes at font scale 1.0 and 2.0; TalkBack walk-through and Accessibility Scanner by the team at step close | done |
| S4.5 ARCore session | `ar` module; Diagnostics screen with pose display; capability report E-04-01 (3 camera modes, all 30 fps; CPU image up to 1920x1080) | done |
| S4.6 Capture paths | ring buffer, VGA JPEG, FBO and PBO readback; T2 passes on the benchmark build (E-04-02) | done |
| S4.7 Capture mode | `capture` module and Capture screen; session folder in the capture contracts (D-0069); first sessions validated against the Python models | done |
| S4.8 Device tests | T2, T4, T9 pass (E-04-02 to E-04-04); soak harness checked at home (E-04-05: memory 457 MB, SEVERE after 3 min while charging); T1, T3, T7, T8 and the 30-minute capture wait for the walking tests at college | waiting for the team |
| S4.9 Study-mode stub | Study screen, `study.json` contract, event log in STUDY mode | done |

Decisions at the start: voice input on-device only (D-0064), walking tests on readiness (D-0065), OpenGL path for the Step 4 AR session and capture (D-0066).

Notes from the autonomous run (D-0041):
- Long CPU runs on the laptop reach 93 to 95 C on one core. Run them through `tools/thermal-guard.sh` (pauses at 90 C), keep the lid open, and use the charger.
- The optional `llm` group (PyTorch CPU, transformers) is installed in `server/.venv`; the two development models are in `~/.cache/huggingface` (1.4 GB). Run CPU-model scripts with `HF_HUB_OFFLINE=1 uv run --group llm ...`.

## 4. Open questions for the team
| Question | Why it matters | Needed by |
|---|---|---|
| Capstone review and submission dates (the team will decide as the work moves on) | The plan may need an earlier demonstration (`STEPS.md`, Calendar) | When known |
| Which GPU server (college machine or the A5000 workstation)? | Step 5 sets it up | Step 5 |
| Ten to twenty real need phrasings from the team (optional) | A sanity check of the prompt templates before Step 5 | Step 5 |
| PJ block: the ground-floor label and rough corridor lengths (D-0061) | Step 6 needs them | Step 6 |

Answered on 2026-10-11: Kotlin package root `org.beliefnav` (D-0034); pushes in Step 1 (D-0035); logo approved (D-0025); teammates' GitHub access not needed for now; phone is the 8 GB RAM, 256 GB storage variant; one Claude Code session at a time (D-0031); teaching notes per step (D-0032). Still open from Claude's suggestions: the early look-alike photo test.

## 5. Building facts (from the team, D-0042 and D-0061)
- Target building: **PJ block**, 7 floors. ISE department on the **5th floor**: classrooms CR 501 to CR 510, labs LAB 1 to LAB 5, lecturers' cabins with names in the middle.
- Floors 4, 5 and 6 share one layout: three horizontal corridors joined by two vertical corridors, classrooms along the top and bottom, labs at the four outer corners, two central cabin blocks, four entry or exit points. The floor is close to symmetric under a half turn, so it has look-alikes within a floor as well as across floors.
- Room numbers carry the floor (CR 403, CR 503, CR 603); cabin names and wall infographics differ per floor. Plates read like "ISE - UG - CR 504".
- Stairs and lifts (from the team): all four entries are staircases; there are two lifts, one on each side, near the ends of the long middle corridor on the cabin side. The simulation keeps a simpler arrangement (one lift at the north entry, stairs at the other three); the team agreed this precision is not needed in simulation. Step 6 maps the real ones.
- Not known yet: the ground-floor label and true dimensions (the simulation assumes a 60 m by 36 m floor).
- Data: layout sketch `~/Downloads/Your paragraph text.png`; floor 5 corridor video and frames in `~/Projects/capstone/offline_pipeline/data/` (outside the repository; the `slam_output` there is a stub).

## 6. Machine facts (verified)
- Laptop: Fedora 44, Ryzen 7 7735HS (16 threads), 12 GB RAM (about 7 GB usually free), 8 GB swap, about 285 GB free disk. Installed: git 2.56, gh 2.97 (logged in as sumanthd032), uv 0.12.21, Node 22.23, Docker 29.9, ImageMagick 7.1. Android Studio 2026.2.1 installed in `~/.local/opt/android-studio`. Android SDK installed by the first-run wizard in `~/Android/Sdk` (4.2 GB: platform android-37.0, build-tools 36.0.0, platform-tools). The downloaded tarball (1.5 GB) is still in `~/Downloads` and can be deleted. System Java is 27-ea (not used for builds). `~/.zshrc` has zoxide initialised last (backup `~/.zshrc.bak-2026-10-11`).
- Phone: Samsung Galaxy A56 5G (SM-A566E), Android 16 (API 36, build BP4A.251205.006.A566EXXSECZI3), 7.6 GB RAM visible, 1080 x 2340 at 450 dpi, arm64, Google Play Services for AR 1.56, ARCore with Depth API, no barometer. Connected to the laptop over USB with debugging allowed (2026-10-11). Wi-Fi scan throttling is still on (needed off for capture mode, S4.7). SoC Exynos 1580 (s5e8855). ARCore camera modes (E-04-01): back camera only, 30 fps, 1920x1080 texture, CPU image 640x480, 1280x720 or 1920x1080. ARCore frame timestamps are on the boot clock (elapsedRealtimeNanos), the same clock as SensorEvent, about 140 to 190 ms behind it when read on the GL thread during capture; not on System.nanoTime() as docs/06 6.3 had assumed; T4 residual 0.17 ms (E-04-03, D-0071). With the high-rate sensor permission the IMU delivers 250 Hz accelerometer and gyroscope and 125 Hz magnetometer when asked for 200 Hz (125 Hz for all three without it). Skin throttling thresholds are low: 38, 40, 42, 45 and 47 C for the successive thermal levels. It reached thermal status SEVERE (skin 45 C) after about 20 minutes of camera use while charging on USB.
- GPU server: not confirmed (D-0026).

## 7. Working rules in one paragraph
Pause only at the start and close of each step (D-0029). Ask for anything that is the team's decision. Commit after every finished sub-task with a Conventional Commit and no co-author lines. No em dashes or emoji anywhere. Check `tools/sysmon.sh` before heavy work. Keep this file current whenever a session might end.
