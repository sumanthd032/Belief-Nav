# BeliefNav (Belief-Nav repository): rules and context for Claude Code

Indoor AR navigation on a normal Android phone: vision-based localization with a calibrated, aliasing-aware floor belief (no building hardware, no barometer), plus need-aware, uncertainty-calibrated guidance. BMSCE capstone project (Dept. of ISE); no paper venue is chosen, and the plan ends at the capstone (D-0219). Team: Sumantha, Suchand C Achar, Srajan Bhat, Vishwas Reddy. Guide: Dr. H. S. Guruprasad.

This is the **implementation repository**. The research archive (paper PDFs, literature notes, novelty audit, CPU prototypes) is the separate private repository `sumanthd032/BeliefNav-research` (D-0017).

## Start here, every session
1. Read `HANDOFF.md` (where the work stands and the exact next action).
2. Check the step in `STEPS.md` and the latest step report in `DECISIONS.md`.
3. Run `tools/sysmon.sh --brief` and `git status`. Make sure hooks are installed: `git config core.hooksPath` must print `tools/hooks` (otherwise run `tools/install-hooks.sh`).
4. To begin a step use `/step-start N`; to finish one use `/step-close N`.

## Where things are
| Need | File |
|---|---|
| The whole project explained | `PROJECT.md` |
| The product: customers, delivery (options A and B), pricing, the MVP scope | `PRODUCT.md` |
| How the system is built | `ARCHITECTURE.md` |
| The plan (Step 0 to Step 15) | `STEPS.md` |
| Every decision, plan change and step report | `DECISIONS.md` |
| Current status and next action | `HANDOFF.md` |
| Screens, modes, brand, writing for the UI | `UX.md` |
| Teaching notes per step (for reviews and the viva) | `docs/notes/` |
| Experiment registry | `EXPERIMENTS.md` |
| Data handling | `PRIVACY.md` |
| Components and licences | `THIRD_PARTY.md` |
| GPU server needs | `SERVER_REQUIREMENTS.md` |
| Pinned versions and model hashes | `versions.md` |
| Detailed specs (cite as `docs/NN §x`) | `docs/specs/` (index in `docs/specs/README.md`) |
| Mapping a new building, end to end | `docs/runbooks/new-building.md` |

**Authority.** If code and a spec disagree, the spec wins unless an accepted entry in `DECISIONS.md` says otherwise. When a decision changes a spec, edit the spec in the same commit. `docs/NN` means `docs/specs/NN-*.md`. Decisions are cited as `D-NNNN`.

## How to work with this team
1. **Never assume. Ask.** Hardware, money, people, scope, keys, files and anything the team owns are their decisions. Ask with clear options and a recommendation. For purely technical choices, pick a sensible default, record it in `DECISIONS.md`, and say so in the summary.
2. **Pause points** (D-0029): at the **start** of each step (plan and every question) and at its **close** (full summary and review). Inside a step, ask only when a decision is genuinely the team's.
3. **Explain simply.** Short sentences, plain words, concrete commands they can copy.
4. **Full transparency.** The summary after each step lists everything done on the system: what was installed (with sizes), files created or changed, commands that changed state, commits, pushes, test results, and the `sysmon` state.
5. **Watch the machine.** Run `tools/sysmon.sh` before heavy work (Gradle builds, model downloads or loads, mapping runs, Android Studio). The laptop has 12 GB RAM: cap Gradle memory, avoid the emulator, never run two heavy jobs at once. Stop and tell the team if RAM, swap, disk or temperature warnings appear.
6. **Usage limits are real.** At most one or two background agents, no forks, no large fan-outs. Save progress often: commit, and update `HANDOFF.md` whenever a session might end.
7. **Ask for what you need** (API keys, tokens, files, machine access, building visits) at step start, with the reason and where it will be stored.

## Writing style (enforced by hooks and CI, D-0020)
- No em dashes, no en dashes, no emoji, no decorative symbols, in code, comments, docs and commit messages. Write ranges as "1 to 2" or "1-2".
- Plain, human, engineering prose. No filler phrases (the warning list is in `tools/check_text.py`). Vary sentence length naturally; prefer concrete facts and numbers.
- Main documents describe the current design directly. History, alternatives and changes belong only in `DECISIONS.md` (as neutral "options considered").
- Code follows each language's standard style: PEP 8 with ruff (Python), the Kotlin coding conventions with ktlint (Kotlin), Prettier and ESLint defaults (TypeScript). Comments match the density of the surrounding code and explain why, not what.

## Git
- Default branch `main`. **Commit after every finished sub-task, large or small.** One Claude Code session works at a time, and commits go straight to `main` (D-0031).
- Conventional Commits: `type(scope): subject`, subject at most 72 characters, imperative mood. Types: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert. Scope is the module or area (`belief`, `routing`, `app`, `server`, `mapping`, `studio`, `docs`, `tooling`). Add the sub-task ID at the end of the subject when there is one: `feat(belief): add mixture spawn and merge (S2.3)`.
- **No co-author lines, no tool attribution, no "generated with" lines** in commits or pull requests. The project setting `.claude/settings.json` turns Claude's attribution off; the `commit-msg` hook rejects such lines.
- Never use `--no-verify`. Ask before force-pushing or rewriting history. Push to `origin main` at step close (and when the team asks).
- The repository is **private**. Do not make it public or copy its contents to public places.

## Hard rules for code
1. **Frames.** Map frame M: metres, right-handed, **+y up**, gravity = minus y. ARCore world A: +y up. ARCore camera is OpenGL (minus z forward). OpenCV camera is +z forward, +y down. Convert with `F = diag(1, -1, -1)`. `T_{X<-Y}` maps Y into X. All frame math lives in `core-frames` (Kotlin) and `beliefnav_core.frames` (Python), tested on the same golden fixtures. Never re-derive transforms elsewhere.
2. **Timestamps.** A localization query pairs an image with the ARCore pose **of the same frame timestamp** (ring buffer), never the current pose. Sensor timestamps use `elapsedRealtimeNanos`; convert them into the ARCore base (`docs/17` H1).
3. **No magic numbers.** Every threshold lives in one config object per component and is logged with every experiment.
4. **Pinned versions.** Check `versions.md` before adding or upgrading anything; add the row in the same commit. Record model sha256 and prompt-template versions.
5. **Tests gate done.** A sub-task is complete only when its tests pass. Acceptance criteria come from `STEPS.md` and `docs/10`. CI never needs the building, the phone or the GPU: use fixtures and replays.
6. **Probabilities are calibrated.** Any new probability (confidence, likelihood, score) needs a calibrator and a reliability or ECE test (`docs/07 §9`).
7. **Privacy.** Never persist query images unless `study_mode && consent`. No provider API keys anywhere; never ship keys in the app (`PRIVACY.md`).
8. **Map versions.** Server and client must agree on `map_version`; reject mismatches with HTTP 409.
9. **GPU memory.** All online models share one GPU. Cap vLLM with `--gpu-memory-utilization`. Prefer pure-PyTorch components and AWQ/GPTQ or bf16 checkpoints.
10. **Data paths.** Read data from `$BELIEFNAV_DATA` (default `~/bn-data`) and models through `$HF_HOME`. Never write data into the repository. On WSL, never use `/mnt/c` for data.
11. **One implementation per algorithm.** Phone-side algorithms are pure Kotlin/JVM modules (no Android imports) that also run in the `replay` runner; Python does not re-implement them (D-0023).
12. **Record third-party code.** Add every new library, model or adapted snippet to `THIRD_PARTY.md` when it is added (D-0027).

## Machines
| Machine | Facts | Role |
|---|---|---|
| Dev laptop | Fedora 44, Ryzen 7 7735HS, 12 GB RAM, Radeon 680M (no CUDA), about 284 GB free disk. Android Studio 2026.2.1 in `~/.local/opt/android-studio` (command `android-studio`); builds use its JBR 25.0.3, never the system JDK 27-ea (D-0033). One busy core can reach 93 to 95 C: run long jobs through `tools/thermal-guard.sh` | Steps 0 to 4, Android Studio (phone over USB), Map Studio development |
| Phone | Samsung Galaxy A56 5G (SM-A566E), Android 16, Exynos 1580, **8 GB RAM, 256 GB storage**, ARCore 1.56 + Depth API, **no barometer**. Camera modes: back camera, 30 fps, 1920x1080 texture, CPU image up to 1920x1080 (E-04-01). ARCore frame times use the boot clock, like the IMU (D-0071). Heats fast: skin throttling starts at 38 to 42 C (E-04-05) | App, capture and study device |
| GPU server | College workstation on the 7th floor of the PJ block, BMSCE campus (D-0077): NVIDIA RTX PRO 4500 Blackwell 32 GB (compute capability 12.0, driver 596.51), Intel Xeon 636 (12 cores, 24 threads), 64 GB RAM, Windows 11 Pro for Workstations with **Ubuntu 24.04 in WSL2** (`docs/11 §2.4`, D-0080). C: is a 954 GB NVMe drive holding the WSL disk (capped at 300 GB); D: is a 1.86 TB hard disk for backups only. Reached through Chrome Remote Desktop; Claude Code runs inside WSL there (D-0078). The college network blocks Tailscale and `raw.githubusercontent.com`. Phones on campus Wi-Fi (BMS_Students, 10.100.0.0/16) reach the API directly at `https://10.127.10.230:8443`, through one Hyper-V firewall rule (D-0081) | Step 5 onward: server, models, mapping |

## Commands (filled in as the repository grows)
- Style check: `python3 tools/check_text.py --all`
- System state: `tools/sysmon.sh` (or `--brief`, `--watch 5`)
- Long CPU jobs on the laptop: `tools/thermal-guard.sh COMMAND` (pauses the job at 90 C, resumes at 75 C)
- Hooks: `tools/install-hooks.sh` (once per clone)
- Logo and Android launcher icon: `uv run --no-project --with fonttools==4.66.1 python design/brand/build_logo.py`
- Design tokens to the app theme: `python3 design/build_tokens.py`
- Python tests (from Step 1): `cd server && uv run pytest`
- GPU environment on the server (D-0082): `cd server && uv sync --group gpu`. GPU commands load the data paths with `~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu ...`; checks: `python -m beliefnav_eval.gpu_check` (P0.1), `python -m beliefnav_eval.vision_check` (P0.2)
- Server health (read-only, S5.7): `tools/server-health.sh` (PASS, WARN or FAIL per check; exit status 1 on any FAIL), or the `server-health` skill
- Server services (D-0088): `server/deploy/install-services.sh`; logs `journalctl --user -u beliefnav-api -u beliefnav-vllm -f`; health `curl --cacert ~/.config/beliefnav/tls/server.crt https://127.0.0.1:8443/healthz`
- Mapping pipeline (Step 7): `cd server && uv run beliefnav-map validate SESSION...` (session check, JSON and HTML), `uv run beliefnav-map run SESSION... --name RUN` (resumable stages into `$BELIEFNAV_DATA/mapping_runs/RUN`; a plain video instead: `run VIDEO.mp4 --floor N --name RUN`), `uv run beliefnav-map status RUN_DIR`
- PJ block map (D-0124 to D-0128): `cd server && ../tools/with-services-stopped.sh ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu beliefnav-map run SESSIONS... --name s7_pj_join --config mapping/configs/pj_block.json`, then `uv run beliefnav-map publish RUN_DIR --building bmsce_pj --label vN` (into `$BELIEFNAV_DATA/maps/`, served by `GET /v1/buildings/{building_id}` and `/bundle`). Long GPU runs go through `tools/with-services-stopped.sh` (D-0114); stop a run by its python PID, never with `pkill -f`
- Map Studio (Step 8, D-0131 to D-0133): Node is user-local, so start with `export PATH=$HOME/.local/opt/node-v22.23.3-linux-x64/bin:$PATH`; then `cd apps/map-studio && npm ci`, `npm run lint && npx tsc -b`, `npm test`, `npx vite build` (the API serves `dist` at `https://127.0.0.1:8443/studio/` after `systemctl --user restart beliefnav-api`). Accounts: `cd server && uv run python -m beliefnav_api.studio.accounts create USER ROLE` (one-time password into `~/.config/beliefnav/studio-initial-passwords.txt`), `... accounts list`
- PJ need thresholds (D-0223): from `server/`, `~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_eval.pj_need_eval --bundle MAP/bundle --drafts $BELIEFNAV_DATA/experiments/s12_3_needs2/checked_kept.jsonl --out DIR --write-thresholds`, then restart `beliefnav-api`; a further need draw: `python -m beliefnav_eval.pj_needs --bundle MAP/bundle --out DIR --set seed=N --set id_prefix=pjN`
- Location codes (D-0185), on the server: `cd server && ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env python -m beliefnav_api.codes set PJBMSC bmsce_pj --name "PJ block, BMSCE"` (also `list`, `retire CODE`); served by `GET /v1/codes/{code}`
- Plate reading (D-0138): the anchors stage reads door plates with the resident Qwen3-VL when `TextAnchorConfig.reader="vlm"` (set in `mapping/configs/pj_block.json`); the vLLM service must be running. Faculty details for room captions come from the college's public faculty pages (`$BELIEFNAV_DATA/building/<id>/faculty_<date>.json`, D-0140)
- Localization (Step 9): `/v1/localize` runs inside `beliefnav-api` (index, models and calibrators load at start, about 10 s). Evaluation from `server/` with `~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m ...`: `beliefnav_eval.ground_truth --refine GT_JOINT --map MAP --out DIR` (truth), `beliefnav_eval.localize_eval --map MAP --gt DIR --out OUT [--variants default,...]` (one report), `beliefnav_eval.localize_calib --candidates OUT/candidates.jsonl --coarse-candidates ALL/candidates.jsonl --map-version V` (calibrators), `beliefnav_eval.model_bench s2|lamar ...` (models). A map version without calibrators is refused with HTTP 503 (D-0155): after a new mapping run, run the harness and `localize_calib` before relying on it; Studio publishes copy them. `/healthz` and `tools/server-health.sh` show the loaded versions and calibrators. Python tests on the server need `--env-file ~/.config/beliefnav/server.env` (Java for the replay test); Kotlin JVM checks run there with `JAVA_HOME=~/.local/opt/jdk-25.0.4.1+1 ./gradlew check`
- Server answers on capture sessions (S10.2, E-10-01): from `server/`, `~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_eval.session_fixes --map MAP --out DIR SESSIONS...`, then `beliefnav_eval.ground_truth --refine DIR/prior --map MAP --out DIR/truth`, then `session_fixes ... --truth DIR/truth --exp-id E-...`. Belief replays (replay runner built): `beliefnav_eval.session_replay --bundle MAP/bundle --fixes DIR --out OUT SESSIONS...` (closed loop with the phone's query schedule; `--raise SESSION:T` for T7) and `beliefnav_eval.live_replay --bundle MAP/bundle --out OUT live-*.json`
- Tag poses in M (S10.7, E-10-03): `uv run --group gpu python -m beliefnav_eval.apriltags survey --fixes FIXES_DIR --out DIR SESSIONS...` (fixes from `session_fixes` on the tag sessions)
- Registration error (S10.7, E-10-08): `uv run --group gpu python -m beliefnav_eval.registration --survey SURVEY/tags.json --out DIR SESSION_DIR:DECISIONS.jsonl ...` (decision events with `render_T_M_A`, from the app's log or `session_replay`)
- Offline tables (Step 13, S13.4 to S13.6): `cd server && ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_eval.tables --out $BELIEFNAV_DATA/experiments/tables [--reuse] [--only rq1,rq2,rq3,rq4,s13_5,s13_6,failures]`; GPU load test `python -m beliefnav_eval.s13_6 --load` (live API, temporary key)
- AR checkpoints (Step 10, D-0166): `cd server && uv run --group gpu python -m beliefnav_eval.apriltags sheets` (printable tag PDF into `$BELIEFNAV_DATA/experiments/s10_tags`; tags and plates in `RegistrationConfig`)
- Campus Wi-Fi round trips (P3.6, D-0165), on a laptop on BMS_Students: `python3 tools/latency_walk.py --floor N --spot NAME`, then `--summary` (rows in `$BELIEFNAV_DATA/experiments/p36/rtt.csv`; the server certificate is checked against its pinned fingerprint)
- Final report (D-0218, at most 120 pages): `cd report && latexmk -pdf -outdir=build main.tex`; checks before submission: `python3 tools/report_check.py facts` (numbers against `EXPERIMENTS.md`) and `python3 tools/report_check.py overlap report/build/main.pdf ~/Projects/Capstone-Project/research-papers` (plagiarism self-check against the research archive's papers)
- Python lint and format: `cd server && uv run ruff check . && uv run ruff format --check .`
- Schemas and OpenAPI after a contract change: `cd server && uv run python -m beliefnav_core.schemas.export && uv run python -m beliefnav_api.openapi`
- Kotlin JVM tests (from Step 1): `cd apps/android && ./gradlew test`
- Replay runner: `cd apps/android && ./gradlew :replay:installDist`, then `replay/build/install/replay/bin/replay --bundle DIR --log FILE --out TRACE` (set `JAVA_HOME` to the Android Studio JBR)
- Kotlin tests and ktlint together: `cd apps/android && ./gradlew check`; fix style with `./gradlew ktlintFormat`; stop the daemon afterwards with `./gradlew --stop`
- Android app (needs `apps/android/local.properties` with `sdk.dir`): `cd apps/android && ./gradlew :app:assembleVisitorDebug`, then install with `~/Android/Sdk/platform-tools/adb install -r app/build/outputs/apk/visitor/debug/app-visitor-debug.apk`; the map-maker app (capture mode, D-0186) is the `mapmaker` flavour (`assembleMapmakerDebug`, id `org.beliefnav.app.mapmaker`)
- Device accessibility tests (phone on USB and unlocked): `cd apps/android && ./gradlew :app:connectedVisitorDebugAndroidTest`; add `-Pandroid.testInstrumentationRunnerArguments.shots=true -Pandroid.injected.androidTest.leaveApksInstalledAfterRun=true` to save screenshots to `/sdcard/Android/data/org.beliefnav.app/files/a11y-shots`
- Device timing tests (T2, T10) use the benchmark build (release speed, debug key): `cd apps/android && ./gradlew :app:assembleVisitorBenchmark`, then `adb install -r app/build/outputs/apk/visitor/benchmark/app-visitor-benchmark.apk`; run them from Developer, Diagnostics
- Copy the app's diagnostics reports (JSON, no images) to `$BELIEFNAV_DATA/device/<model>/`: `tools/pull-device-reports.sh`
- Copy capture sessions from the phone to `$BELIEFNAV_DATA/sessions/`: `tools/pull-sessions.sh` (all) or `tools/pull-sessions.sh session_<id>`
- T5 connectivity map (D-0081): `tools/t5-logger.sh start` on the phone over USB before unplugging, then `stop`, `pull` (to `$BELIEFNAV_DATA/experiments/t5/`) and `summary FILE`

## Project memory
Lasting facts about the project, the team and the machines live **in this repository** (`HANDOFF.md`, `DECISIONS.md`, this file), not in a machine's local Claude memory, so every teammate and machine sees them. Update and commit them when something lasting changes.
