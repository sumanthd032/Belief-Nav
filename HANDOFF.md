# Handoff

**To continue in a new Claude Code session:** open Claude Code in this repository and say **"Read HANDOFF.md and continue."** `CLAUDE.md` loads the rules automatically.

Last updated: 2026-10-11

---

## 1. Where we are
| Item | State |
|---|---|
| Current step | **Step 1: Core foundations and shared contracts**, all sub-tasks done 2026-10-11, waiting for `/step-close 1` |
| Next step | Step 2 (belief engine in simulation) and Step 3 (need engine in simulation) |
| Steps done | Step 0 |
| Repository | `~/Projects/Belief-Nav`, GitHub `sumanthd032/Belief-Nav` (private) |
| Research archive | `~/Projects/Capstone-Project`, GitHub `sumanthd032/BeliefNav-research` (private, read-only) |

## 2. What exists now
- Documents: `PROJECT.md`, `ARCHITECTURE.md`, `STEPS.md`, `DECISIONS.md` (D-0001 to D-0042), `UX.md`, `EXPERIMENTS.md`, `PRIVACY.md`, `THIRD_PARTY.md`, `SERVER_REQUIREMENTS.md`, `versions.md`, `README.md`, `CLAUDE.md`.
- Specs: `docs/specs/` (docs/02 to docs/17 except 14, whose decisions are in `DECISIONS.md`).
- Tooling: `tools/check_text.py`, `tools/hooks/` (pre-commit, commit-msg), `tools/sysmon.sh`, `tools/install-hooks.sh`.
- Brand: `design/brand/` (logo, app icon, lockups, generator).
- Claude Code: `.claude/settings.json` (attribution off), skills `/step-start` and `/step-close`.
- CI: `.github/workflows/ci.yml` (text style and commit messages).
- No application code yet. That starts in Step 1.

## 3. Next action
**Autonomous run in progress (D-0041, started 2026-10-11 03:30).** The team is asleep. Claude closes Step 1, then runs Steps 2 and 3 back to back without pausing, closing each step fully (tests, report, teaching note, push). Team-type decisions take the recommended option and are recorded as "Claude (autonomous run, D-0041)". A `systemd-inhibit` process blocks sleep; an hourly session cron job restarts work after a usage-limit stop. When Step 3 closes: stop the inhibitor (`pkill -f 'systemd-inhibit --what=sleep:idle:handle-lid-switch'`), delete the cron job, write the final summary.

**Next action:** close Step 1 (the step-close procedure in `.claude/skills/step-close/SKILL.md`), then start Step 2 with S2.1.

Step 1 sub-tasks (all done, CI green):
| Sub-task | State |
|---|---|
| S1.1 Python workspace | done (`3cf36b8`) |
| S1.2 Frames (Python) and golden fixtures | done (`61d0478`) |
| S1.3 Kotlin JVM build and `core-frames` | done (`86a6c38`) |
| S1.4 `ClockMap` | done (`2527a29`) |
| S1.5 Configuration | done (`82baa4d`) |
| S1.6 Schemas and contract tests | done (`49cfaa2`) |
| S1.7 Calibration toolkit | done (`1f79db8`) |
| S1.8 Synthetic mini-building v0 | done (`e5ba767`) |
| S1.9 CI | done (`7823dd5`); pushed, CI run 38088935936 green (style, Python, Kotlin) |

Decisions at the start: Kotlin package root `org.beliefnav` (D-0034); push once after S1.9 and again at close (D-0035). Technical decisions so far: Kotlin build conventions (D-0036); config objects, their hash and the `core-contracts` module (D-0037); data contracts (D-0038); calibration toolkit (D-0039); synthetic mini-building (D-0040). `~/.gradle/gradle.properties` now points Gradle at the Android Studio JBR. Technical defaults (a `core-contracts` module, hand-written matrices, JUnit 6, ktlint CLI, unit-suffixed angle fields, JSON Schemas now and OpenAPI in Step 9, Kotlin calibrator application in Step 2) are recorded in `DECISIONS.md` with the sub-task that uses them.

Toolchain prepared before the step (candidates, pinned when first used):
| Tool | Version | Check |
|---|---|---|
| Gradle (wrapper) | 9.8.0, distribution sha256 `bafd5ce9cfaea0fbccfdc8439a1ac42fbd4cd9c89dc9a988228d8a2639a58e6c` | Runs on the Android Studio JBR 25.0.3 |
| Kotlin Gradle plugin | 2.4.20 | Compiles to JVM 17 bytecode with JBR 25 |
| JUnit | 6.1.3 (BOM) | One test passed |
| Python | 3.12.14 (uv) | Installed |
| Python packages (uv cache) | numpy 2.5.4, scipy 1.18.1, pydantic 2.14.0, pytest 9.1.1, hypothesis 6.168.5, matplotlib 3.11.2, jsonschema 4.26.0, ruff 0.17.0 | Imported successfully |

Gradle must not use the shell's `JAVA_HOME` (JDK 27-ea): S1.3 sets `org.gradle.java.home` in `~/.gradle/gradle.properties` to `~/.local/opt/android-studio/jbr`. The network was unstable on 2026-10-11, so Gradle keeps its retry settings.

## 4. Open questions for the team
| Question | Why it matters | Needed by |
|---|---|---|
| Capstone review and submission dates (the team will decide as the work moves on) | The plan may need an earlier demonstration (`STEPS.md`, Calendar) | When known |
| Which GPU server (college machine or the A5000 workstation)? | Step 5 sets it up | Step 5 |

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
