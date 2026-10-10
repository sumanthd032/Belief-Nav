# Handoff

**To continue in a new Claude Code session:** open Claude Code in this repository and say **"Read HANDOFF.md and continue."** `CLAUDE.md` loads the rules automatically.

Last updated: 2026-10-11

---

## 1. Where we are
| Item | State |
|---|---|
| Current step | **Step 0: Repository and working system**, closed 2026-10-11 (report D-0030) |
| Next step | **Step 1: Core foundations and shared contracts** (laptop only) |
| Steps done | Step 0 |
| Repository | `~/Projects/Belief-Nav`, GitHub `sumanthd032/Belief-Nav` (private) |
| Research archive | `~/Projects/Capstone-Project`, GitHub `sumanthd032/BeliefNav-research` (private, read-only) |

## 2. What exists now
- Documents: `PROJECT.md`, `ARCHITECTURE.md`, `STEPS.md`, `DECISIONS.md` (D-0001 to D-0030), `UX.md`, `EXPERIMENTS.md`, `PRIVACY.md`, `THIRD_PARTY.md`, `SERVER_REQUIREMENTS.md`, `versions.md`, `README.md`, `CLAUDE.md`.
- Specs: `docs/specs/` (docs/02 to docs/17 except 14, whose decisions are in `DECISIONS.md`).
- Tooling: `tools/check_text.py`, `tools/hooks/` (pre-commit, commit-msg), `tools/sysmon.sh`, `tools/install-hooks.sh`.
- Brand: `design/brand/` (logo, app icon, lockups, generator).
- Claude Code: `.claude/settings.json` (attribution off), skills `/step-start` and `/step-close`.
- CI: `.github/workflows/ci.yml` (text style and commit messages).
- No application code yet. That starts in Step 1.

## 3. Next action
Start Step 1 with `/step-start 1`, preferably in a **new** Claude Code session opened in this folder. Before that:
- Android Studio 2026.2.1 (Rabbit 1) is installed in `~/.local/opt/android-studio` (menu entry and the `android-studio` command). Its bundled JDK is JBR 25.0.3, which Step 1 uses for Gradle (D-0033). Open it once and run the setup wizard to install the Android SDK and accept its licences (needed by Step 4).
- `~/.zshrc` sets `JAVA_HOME` to the system JDK 27-ea. Gradle must not use it: Step 1 points Gradle at the Android Studio JBR through `~/.gradle/gradle.properties` (user level, other Java work is unaffected).

## 4. Open questions for the team
| Question | Why it matters | Needed by |
|---|---|---|
| Capstone review and submission dates | The plan may need an earlier demonstration (`STEPS.md`, Calendar) | Step 1 start |
| Will more than one teammate run Claude Code sessions in parallel? | Decides branches and pull requests versus straight-to-main commits | Step 2 |
| Which GPU server (college machine or the A5000 workstation)? | Step 5 sets it up | Step 5 |

Answered on 2026-10-11: logo approved (D-0025); teammates' GitHub access not needed for now; phone is the 8 GB RAM, 256 GB storage variant.

## 5. Machine facts (verified)
- Laptop: Fedora 44, Ryzen 7 7735HS (16 threads), 12 GB RAM (about 7 GB usually free), 8 GB swap, about 285 GB free disk. Installed: git 2.56, gh 2.97 (logged in as sumanthd032), uv 0.12.21, Node 22.23, Docker 29.9, ImageMagick 7.1. Android Studio 2026.2.1 installed (see section 3); the Android SDK and adb come with its first-run wizard. The downloaded tarball (1.5 GB) is still in `~/Downloads` and can be deleted. System Java is 27-ea (not used for builds). `~/.zshrc` has zoxide initialised last (backup `~/.zshrc.bak-2026-10-11`).
- Phone: Samsung Galaxy A56 5G, 8 GB RAM, 256 GB storage, ARCore with Depth API, no barometer. In the team's hands.
- GPU server: not confirmed (D-0026).

## 6. Working rules in one paragraph
Pause only at the start and close of each step (D-0029). Ask for anything that is the team's decision. Commit after every finished sub-task with a Conventional Commit and no co-author lines. No em dashes or emoji anywhere. Check `tools/sysmon.sh` before heavy work. Keep this file current whenever a session might end.
