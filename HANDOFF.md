# Handoff

**To continue in a new Claude Code session:** open Claude Code in this repository and say **"Read HANDOFF.md and continue."** `CLAUDE.md` loads the rules automatically.

Last updated: 2026-10-11

---

## 1. Where we are
| Item | State |
|---|---|
| Current step | **Step 3: Need engine in simulation**, next (autonomous run, D-0041) |
| Next step | Step 4 (Android app foundation) after Step 3 |
| Steps done | Step 0 (D-0030), Step 1 (D-0043), Step 2 (D-0051) |
| Repository | `~/Projects/Belief-Nav`, GitHub `sumanthd032/Belief-Nav` (private) |
| Research archive | `~/Projects/Capstone-Project`, GitHub `sumanthd032/BeliefNav-research` (private, read-only) |

## 2. What exists now
- Documents: `PROJECT.md`, `ARCHITECTURE.md`, `STEPS.md`, `DECISIONS.md` (D-0001 to D-0052), `UX.md`, `EXPERIMENTS.md`, `PRIVACY.md`, `THIRD_PARTY.md`, `SERVER_REQUIREMENTS.md`, `versions.md`, `README.md`, `CLAUDE.md`.
- Specs: `docs/specs/` (docs/02 to docs/17 except 14, whose decisions are in `DECISIONS.md`).
- Tooling: `tools/check_text.py`, `tools/hooks/` (pre-commit, commit-msg), `tools/sysmon.sh`, `tools/install-hooks.sh`.
- Brand: `design/brand/` (logo, app icon, lockups, generator).
- Claude Code: `.claude/settings.json` (attribution off), skills `/step-start` and `/step-close`.
- CI: `.github/workflows/ci.yml` (text style and commit messages).
- No application code yet. That starts in Step 1.

## 3. Next action
**Autonomous run in progress (D-0041, started 2026-10-11 03:30).** The team is asleep. Claude closes Step 1, then runs Steps 2 and 3 back to back without pausing, closing each step fully (tests, report, teaching note, push). Team-type decisions take the recommended option and are recorded as "Claude (autonomous run, D-0041)". A `systemd-inhibit` process blocks sleep; an hourly session cron job restarts work after a usage-limit stop. When Step 3 closes: stop the inhibitor (`pkill -f 'systemd-inhibit --what=sleep:idle:handle-lid-switch'`), delete the cron job, write the final summary.

**Next action:** Step 3, sub-task S3.10 (FastAPI need and verify endpoints).

### Step 3 plan (autonomous, D-0041)
| Sub-task | Produces | State |
|---|---|---|
| S3.1 Need world | `beliefnav_sim.need_world`: PJ worst building plus objects (printers, water, seating, chargers, first aid, notice boards), timetables, need intents and classes, a synthetic need generator with satisfying sets and context times | done |
| S3.2 Model backend | `server/need` (`beliefnav_need`): `NeedModel` interface (expand, score yes/no), deterministic stub, CPU Hugging Face backend; versioned prompt templates (D-0053) | done |
| S3.3 Retrieval | embeddings (hashing stub, small CPU model), top-40, named-entity recall | done |
| S3.4 Calibration and conformal | score calibrator, Mondrian PAC split conformal, clarify above K_max, help-desk fallback (D-0054) | done |
| S3.5 Cost-aware sets | lambda family, thresholds on split 1, lambda chosen by expected walking on split 2 (D-0055) | done |
| S3.6 Availability | hours, timetables, priors, decaying verification cache with a fitted half-life | done |
| S3.7 Visiting order | exact DP and greedy baselines, brute force up to 8 (done before S3.5, which needs it) | done |
| S3.8 Verification | Bayes update with a confusion matrix, replanning, user override, closed-loop search replay | done |
| S3.9 Certified loop | Learn-then-Test over (lambda, t, tau_v) by replaying calibration needs (D-0056) | done |
| S3.10 API | FastAPI `/v1/need`, `/v1/verify`, `/healthz` on the stub backend; OpenAPI in `schemas/` | next |
| S3.11 Evaluation | coverage per class at alpha 0.05, 0.1, 0.2; set sizes; clarification rate; walking at equal coverage; bad outcomes against the certified level; E-03-xx | to do |

Battery-aware order: code and stub-backend experiments first; model downloads and CPU-model runs when the charger is connected or at the end.

**Battery warning (2026-10-11 about 07:40):** the laptop was running on battery (charger not connected), 38% and discharging. A watchdog releases the sleep block at 10% so the machine can hibernate cleanly. If the session stopped, plug in the charger and start Claude Code with "Read HANDOFF.md and continue".

### Step 2 plan (autonomous, D-0041)
| Sub-task | Produces | State |
|---|---|---|
| S2.1a Contracts 1.1.0 | `WifiFingerprintSet`, `decision` event, `cov6` convention in `docs/06 §2.2` (D-0044) | done |
| S2.1b PJ-like buildings | `beliefnav_sim.pj_building`: floors 4 to 6, CR x01 to x10, LAB 1 to 5, named cabins, Wi-Fi fingerprints; worst and mild cases in `fixtures/buildings/` | done |
| S2.1c Simulator | `beliefnav_sim.session`: walking agent, ARCore drift and resets, server fixes with confusers and calibrated `p_correct`, OCR with digit confusion, Wi-Fi, stairs and lift events, ground truth; event logs (D-0045) | done |
| S2.2 Alignment filter | Kotlin `core-map` (building lookups) and `belief`: 4-DoF EKF, gates, anchor re-expression, render smoother (D-0046) | done |
| S2.3 Mixture belief | `belief`: association, `p_D`, spawn, prune, merge, text, Wi-Fi, motion, map-matching, log-linear fusion, integrity, commit (D-0047) | done |
| S2.4 Routing | `routing`: line-graph A*, off-route, name search, common prefix (the information-seeking choice moves to `active`) | done |
| S2.5 Prompts | `active`: observation model, information gain per second, fallback, walking and wheelchair effort, information-seeking prefix | done |
| S2.6 Decision layer | `decision`: policy table and guidance state machine (D-0048) | done |
| S2.7 Replay runner | `replay`: batch (log in, trace out) and interactive (stdin/stdout, for closed-loop prompts); regression logs in `fixtures/eventlogs` | done |
| S2.8 Evaluation | `server/eval` (`beliefnav_eval`): integrity-availability, TTC, ablations, LTT for `tau_commit`, prompts vs passive vs random, prefix availability; `EXPERIMENTS.md` rows | next |
| S2.9 Tests and CI | unit tests per `docs/06 §10`, replay regression logs, CI | to do |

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
