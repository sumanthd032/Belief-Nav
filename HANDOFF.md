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
Wait for the team to read the Step 0 summary, then run `/step-start 1`. Questions already known for Step 1:
1. **JDK for the Kotlin build (S1.3):** install Android Studio now and use its bundled JDK 21 (about 3 GB now, needed in Step 4 anyway), or a standalone JDK 21 (about 200 MB)?

## 4. Open questions for the team
| Question | Why it matters | Needed by |
|---|---|---|
| Approve the logo and colours (D-0025 is `Proposed`) | App theme and Map Studio use them | Step 4 |
| GitHub usernames of Suchand, Srajan and Vishwas, if they should get access | Collaborators on the private repository | Any time |
| Which GPU server (college machine or the A5000 workstation)? | Step 5 sets it up | Step 5 |
| Galaxy A56 RAM variant (Settings, About phone) | Memory budget of the app | Step 4 |

## 5. Machine facts (verified)
- Laptop: Fedora 44, Ryzen 7 7735HS (16 threads), 12 GB RAM (about 7 GB usually free), 8 GB swap, about 285 GB free disk. Installed: git 2.56, gh 2.97 (logged in as sumanthd032), uv 0.12.21, Node 22.23, Docker 29.9, ImageMagick 7.1. Not installed: Android Studio, Android SDK, adb, Kotlin, Gradle. System Java is 27-ea (not used for builds).
- Phone: Samsung Galaxy A56 5G, ARCore with Depth API, no barometer. In the team's hands.
- GPU server: not confirmed (D-0026).

## 6. Working rules in one paragraph
Pause only at the start and close of each step (D-0029). Ask for anything that is the team's decision. Commit after every finished sub-task with a Conventional Commit and no co-author lines. No em dashes or emoji anywhere. Check `tools/sysmon.sh` before heavy work. Keep this file current whenever a session might end.
