# Handoff

**To continue in a new Claude Code session:** open Claude Code in this repository and say **"Read HANDOFF.md and continue."** `CLAUDE.md` loads the rules automatically.

Last updated: 2026-10-14 (S7.4 reconstruction done, D-0098; campus network path accepted, D-0081, E-05-09)

---

## 1. Where we are
| Item | State |
|---|---|
| Current step | **Step 7 (offline mapping pipeline), started early on 2026-10-12** (D-0093 to D-0095): S7.0 to S7.8 on public, home and corridor data; S7.9, S7.10 and G3 wait for the Step 6 scans. Step 5 closed (D-0091); calibrator fixed (D-0092) |
| Carried to the campus visit | The A56 field tests (D-0072), planned for 2026-10-15, and the last part of S5.6, the T5 walk (D-0090). The network path itself passed on 2026-10-14 (D-0081 Accepted, E-05-09). Both must be done before Step 6 |
| Steps done | Step 0 (D-0030), Step 1 (D-0043), Step 2 (D-0051), Step 3 (D-0058), Step 4 (D-0073), Step 5 (D-0091) |
| Where Claude runs | On the GPU server inside WSL (D-0078), repository at `~/beliefnav`. The laptop session stays idle while the server session holds the step (D-0031); on the laptop the repository is `~/Projects/Belief-Nav`, so run `git pull` there first |
| Repositories | GitHub `sumanthd032/Belief-Nav` (private); research archive `sumanthd032/BeliefNav-research` (private, read-only), cloned on the server at `~/beliefnav-research` |
| Pushes | Push to `origin main` after each finished sub-task (team, 2026-10-12, for Step 5 and the work that follows). Everything so far is pushed and CI is green |

## 2. Next action
**Step 7 is paused after S7.4 (D-0100).** It is tested and redone on the floor 5 and 6 scans of 2026-10-15; S7.5 to S7.10 are built on that data. First rework item: keyframes from recording-path (MP4) sessions, which the scans use.
- Data (D-0094): the team uploads `a56_sessions.zip` and `pj_corridor.zip` from the laptop with Chrome Remote Desktop; Claude moves them into `~/bn-data/sessions/` and `~/bn-data/datasets/pj_corridor/` and deletes the copy in Windows Downloads. Three small LaMAR CAB iPhone sessions go to `~/bn-data/datasets/lamar_cab/`. The home sessions are deleted from the server when Step 7 closes.
- What may need rework after the Step 6 scans is listed in D-0093.
- **Product (2026-10-13, D-0096, D-0097):** BeliefNav is built as a product (`PRODUCT.md`); the MVP is two floors of the PJ block, option A (one app, location codes); the floors are 5 and 6 (D-0099). In Step 7 the map store and bundle serve many buildings chosen by `building_id` (`PRODUCT.md` §9).
- **Progress (2026-10-12):** S7.0 validator (`f5fdecf`), S7.1 stage runner and CLI (`1fe176d`), LaMAR adapter (`17afdbd`; three CAB sessions converted into `~/bn-data/sessions/lamar/`, all PASS except the absent phone summary), S7.2 keyframes (`d17e7cd`; run `~/bn-data/mapping_runs/lamar_cab3`: 632 keyframes over 199 m). S7.3 features and gated pairs (`44a14e5`). S7.4 reconstruction (2026-10-14, D-0098): new `matches` and `reconstruct` stages and a video input; corridor run E-07-01 (all 206 keyframes, 1.03 px, corridor legs at 89.8 degrees), LaMAR run E-07-02 (alignment RMSE 6 cm, gravity 0.41 degrees; the third session fragments, a QA item), gate check E-07-03. Paused here (D-0100). The PJ corridor video arrived on 2026-10-12 (`~/bn-data/datasets/pj_corridor/corridor.mp4`, 68.5 s, 1920x1080 at 30 fps, sha256 837861c7...; Windows copy deleted; frames are taken from the video, so the 343 extracted frames are not needed). The A56 sessions upload is still pending.

**S5.6, the network path: passed on 2026-10-14 (D-0081 Accepted, E-05-09).** From the 5th floor of the PJ block, phones and laptops on BMS_Students Wi-Fi (10.100.0.0/16) reach `https://10.127.10.230:8443` directly. The team added the Hyper-V rule `BeliefNav-8443` (TCP 8443 from 10.100.0.0/16 only; setup skill F6). Laptop round trip p50 3.3 ms, phone about 8.5 ms, upload 9.2 MB/s; the certificate matches the app pin. The documents no longer name Tailscale.
Still to do for S5.6:
1. **T5 walk (with the field tests).** Before unplugging the phone: `tools/t5-logger.sh start` (3 h by default). Walk stairwells, a lift ride, lift lobbies and at least one other floor during T1 and T8. Afterwards `tools/t5-logger.sh stop`, `pull`, and `summary FILE`; record the dead zones and recovery times in E-05-09 or a new row. Queued-query recovery after a lift needs the app's server client (S9.6).
2. **Server session:** run `tools/server-health.sh`. Its inbound check was rewritten on the laptop and has not run on the server yet; it should PASS for `BeliefNav-8443=10.100.0.0/...`.
3. **Team, optional:** `Get-NetAdapter | Select-Object Name, LinkSpeed` on Windows. Uploads stopped near 92 Mbit/s although the adapter (Intel I226-LM) supports 2.5 Gbit/s, so the port or the campus switch may run at 100 Mbit/s.

Step 6 starts only after the T5 walk and the Step 4 field tests pass, or have a recorded fallback (D-0072, D-0090).

**The A56 field tests (Step 4, D-0072)**, planned for 2026-10-15, before Step 6. Done on 2026-10-14: a fresh benchmark build (with `depth_t_ns`, D-0074) is installed on the phone, its 4 earlier sessions kept, and Wi-Fi scan throttling is off (`settings get global wifi_scan_throttle_enabled` prints 0). Rebuild only if the app code changes: `cd apps/android && ./gradlew :app:assembleBenchmark`, then `~/Android/Sdk/platform-tools/adb install -r app/build/outputs/apk/benchmark/app-benchmark.apk`. Start the T5 logger first (above); start each test with the phone cool and unplugged.
- T1: Developer, Soak test (T1), 30 min, walk the corridors holding the phone up.
- T3: Developer, OCR test (T3), a door plate's text, Read here at 0.5, 1, 2, 3 and 4 m, then Save.
- T7: Capture mode, Test session: walk, lower the phone 10 s, pocket 20 s and 30 s, raising it after each.
- T8: Capture mode, Stair bridge (Stairs start and end taps, Set floor on arrival) and Lift lobby (Lift door taps) sessions.
- A 30-minute Mapping (S1) capture with no dropped frames; check `gl_work_ms_p95` in its summary if any drop.
- A TalkBack walk-through of the main flow.

Afterwards: `tools/pull-device-reports.sh`, `tools/pull-sessions.sh`, the T4 and T9 tools on the sessions, rows E-04-06 onward in `EXPERIMENTS.md`, and a G1 entry in `DECISIONS.md`.

## 3. Step 5 result (D-0091)
| Sub-task | State | Records |
|---|---|---|
| S5.1 Machine facts | done | D-0077 to D-0081 |
| S5.2 Setup skill and base stack | done: WSL Ubuntu, uv, Python 3.12.14, torch 2.14.1+cu130 in the `gpu` group; P0.1 passes (capability 12.0, bf16 matmul 135 to 150 TFLOPS) | D-0082, E-05-01 |
| S5.3 Vision stack (P0.2) | done: pycolmap, hloc, LightGlue, ALIKED, MegaLoc, PoseLib, docTR; all six checks pass on the GPU | D-0083, E-05-02 |
| S5.4 Vision-language model (P0.3) | done: Qwen3-VL-8B-Instruct FP8 resident (team choice over the tie-break's AWQ); one VLM for language and vision (D-0016 holds) | D-0084 to D-0087, E-05-03, E-05-04 |
| S5.5 API online | done except the inbound rule (S5.6): `beliefnav-vllm` and `beliefnav-api` systemd user services, TLS on 8443, linger on, Windows keep-alive task | D-0088, E-05-05 |
| S5.6 Network (P0.4) | path passed on 2026-10-14: direct campus Wi-Fi, one Hyper-V rule for 8443; the T5 walk is left (D-0090) | D-0081 (Accepted), E-05-06, E-05-09 |
| S5.7 Health check | done: `tools/server-health.sh` and the `server-health` skill (read-only) | |
| S5.8 Versions | done | `versions.md` |
| S5.9 API keys | done: `X-API-Key` on every route but `/healthz`, hashed store, issue and revoke tool | D-0089, `docs/06 §2.7` |

Open follow-ups:
- **Keep-alive fixed (2026-10-12).** The task's hidden PowerShell had ended once with 0xC000013A (closed as if by Ctrl+C or a closing console) and was not restarted. The team changed the action to a loop, `while ($true) { wsl.exe -d Ubuntu-24.04 --exec sleep infinity; Start-Sleep 10 }`; ending the `sleep` on purpose brought a new one back in 11 s. Health check 20 of 20.
- **Need calibrator: fixed (D-0092, E-05-07, E-05-08).** Unclipped log-odds from every backend and held-out selection between the fused and the log-odds-only models; the name-found inversion is gone (0.181 to 0.865). Open: ECE 0.058 under the phrasing split, which needs NeedQA (D-0060). Earlier finding, for the record: The clip of P(Yes) at 1e-6 in `calibrate.features` ties half of the 8B model's pairs (AUROC 0.967 unclipped, 0.928 clipped); the fused model ranked the 118 name-found pairs backwards in one run (AUROC 0.12). Fix: log-odds straight from the log-probs, a held-out check of the fused model against the log-odds-only calibrator, explicit handling of name-found pairs; re-run E-03-05 and E-05-04.
- **Harmless warning** in `need/src/beliefnav_need/planner.py:109`: a multiply over an `np.empty` array can meet `0 * inf` in cells that the next line overwrites; it shows up only now and then in the full test run. A one-line cleanup (`np.errstate` or masking first).

## 4. The server in practice
- **Health:** `tools/server-health.sh` (or the `server-health` skill): one PASS, WARN or FAIL line per check, about 5 seconds; all checks pass on 2026-10-12. `tools/sysmon.sh` works here too (no CPU temperature in WSL; it watches the GPU temperature).
- **Services:** `beliefnav-vllm` (vLLM 0.31.0, `Qwen/Qwen3-VL-8B-Instruct-FP8`, 127.0.0.1:8001 only) and `beliefnav-api` (`beliefnav_api.serve`, HTTPS on 0.0.0.0:8443). Unit files in `server/deploy/systemd/`, installed by `server/deploy/install-services.sh`. Logs: `journalctl --user -u beliefnav-api -u beliefnav-vllm -f`. A restart of the API loads the fitted need state from `~/bn-data/models/need-fitted` in seconds; a change to the fit settings refits for about 11 minutes.
- **After a reboot or power cut:** someone signs in once over Chrome Remote Desktop; the Windows task "BeliefNav WSL keep-alive" starts WSL (a hidden PowerShell running `wsl.exe ... sleep infinity`), linger lets systemd start both services. Run the health check about 3 minutes later.
- **Certificate:** self-signed, `~/.config/beliefnav/tls/` (key mode 600), valid until 2029-10-11; the app pins `sha256/biLf1SgH2N1Vd4ZfZ2lWrDMo3DTy5sDz7oP8DmwVwHM=`. A new certificate means a new app build.
- **API keys:** `~/.config/beliefnav/api-keys.json` (hashes only, mode 600). Issue, list, revoke: `python -m beliefnav_api.keys ...` (setup skill F5).
- **Inbound:** the Hyper-V rule `BeliefNav-8443` (created 2026-10-14) opens TCP 8443 to campus Wi-Fi, 10.100.0.0/16, only; the default stays Block (D-0081, setup skill F6). Remove it with `Remove-NetFirewallHyperVRule -Name BeliefNav-8443` in an administrator PowerShell.
- **Environments:** the workspace in `server/.venv` with the `gpu` group (always `uv sync --group gpu`; a plain `uv sync` removes the CUDA torch); vLLM in its own project `server/vllm-env/`. GPU commands: `~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu ...` (Claude's shell does not read `~/.profile`). `.claude/settings.local.json` on the server allows `uv lock`, `uv sync` and `uv run`.
- **vLLM on this machine** needs `~/.config/beliefnav/vllm.env` (`VLLM_USE_DEEP_GEMM=0`, `VLLM_USE_FLASHINFER_SAMPLER=0`: no CUDA toolkit), `--gpu-memory-utilization 0.45` and images capped at 1,003,520 pixels. It holds about 15.5 GB of the GPU.
- **Downloads through the college network:** Hugging Face with `HF_HUB_DISABLE_XET=1` and `hf download --max-workers 1` (one stream, about 11 MB/s; parallel downloads drop to 0.2 MB/s). On Windows, `curl.exe` needs `--ssl-no-revoke`. `raw.githubusercontent.com` is blocked.
- **Space:** `~/bn-data` 28 GB (models 28 GB of it), environments about 13 GB; about 234 GB free on the 300 GB WSL disk, about 600 GB free on C:.
- **GitHub tokens (D-0079):** two fine-grained tokens made 2026-10-12, both expire on **2027-01-10**. Before then the team makes new ones and replaces them in `~/.git-credentials` and `gh auth login`.

## 5. What exists now
- Documents: `PROJECT.md`, `ARCHITECTURE.md`, `STEPS.md`, `DECISIONS.md` (D-0001 to D-0091), `UX.md`, `EXPERIMENTS.md` (E-02-01 to E-05-06), `PRIVACY.md`, `THIRD_PARTY.md`, `SERVER_REQUIREMENTS.md`, `versions.md`, `README.md`, `CLAUDE.md`; teaching notes `docs/notes/step-00.md` to `step-05.md`.
- Specs: `docs/specs/` (docs/02 to docs/17 except 14, whose decisions are in `DECISIONS.md`).
- Kotlin (`apps/android`): pure JVM modules `core-contracts`, `core-frames`, `core-map`, `belief`, `routing`, `active`, `decision`, `replay` (D-0023); Android modules `app`, `ar` and `capture`.
- Python (`server`, uv workspace): `beliefnav_core`, `beliefnav_sim`, `beliefnav_eval` (Step 2 to 5 evaluations, including `gpu_check`, `vision_check`, `step5_vlm`, `step5_calib`), `beliefnav_need` (the need engine, with the vLLM backend `vllm.py`), `beliefnav_api` (FastAPI app, `serve` entry point, `keys` tool). `server/vllm-env/` holds vLLM; `server/deploy/` the systemd units.
- Contracts and fixtures: `schemas/` (JSON Schemas and `api/v1/openapi.json`, now with the `X-API-Key` scheme), `fixtures/`.
- Reports: `server/eval/reports/step02.md` to `step05_vlm.md`; raw outputs in `~/bn-data/experiments/`; on the laptop, device reports in `~/bn-data/device/` and capture sessions in `~/bn-data/sessions/`.
- Skills: `step-start`, `step-close`, `setup-server` (parts A to F), `server-health`.
- Tooling and CI: `tools/` (style check, hooks, sysmon, thermal guard, server health, report and session pull tools), `.github/workflows/ci.yml`.

## 6. Open questions for the team
| Question | Why it matters | Needed by |
|---|---|---|
| Visitors without BMS_Students sign-in cannot reach the server (D-0081): accept for the MVP, or plan a path for them (a guest network rule, or option 3b) | The product's visitor case (`PRODUCT.md`) | Before the user study |
| Does the server PC switch itself back on after a power cut, or does someone press the button? (check the BIOS power-on setting at the next visit) | The services restart on their own only once Windows is up and someone signs in | Soon |
| Capstone review and submission dates | The plan may need an earlier demonstration (`STEPS.md`, Calendar) | When known |
| PJ block: the ground-floor label and rough corridor lengths (D-0061) | Step 6 needs them | Step 6 |
| Ten to twenty real need phrasings from the team (optional) | A check of the prompt templates on the server model | Step 12 |

Answered on 2026-10-14: the network test ran on the 5th floor on 2026-10-14; the inbound rule is limited to campus Wi-Fi (10.100.0.0/16); the server's address 10.127.10.230 is static (DHCP off); the upload-test key `2c5a660a` is revoked (a request with it gets 401); the field tests and the T5 walk are planned for 2026-10-15.

Answered on 2026-10-12: the server is the college workstation on the 7th floor of the PJ block; the team has admin rights; a 300 GB cap on C: for the project; Tailscale is blocked by the college network; the guide approved a VPN or tunnel from this PC; FP8 over AWQ (D-0086); per-device API keys before any inbound rule (D-0089); pushes after each sub-task during Step 5; the GitHub tokens expire on 2027-01-10.

Answered on 2026-10-11: Kotlin package root `org.beliefnav` (D-0034); pushes in Step 1 (D-0035); logo approved (D-0025); teammates' GitHub access not needed for now; phone is the 8 GB RAM, 256 GB storage variant; one Claude Code session at a time (D-0031); teaching notes per step (D-0032). Still open from Claude's suggestions: the early look-alike photo test.

## 7. Building facts (from the team, D-0042 and D-0061)
- Target building: **PJ block**, 7 floors. ISE department on the **5th floor**: classrooms CR 501 to CR 510, labs LAB 1 to LAB 5, lecturers' cabins with names in the middle. The GPU server is on the 7th floor.
- Floors 4, 5 and 6 share one layout: three horizontal corridors joined by two vertical corridors, classrooms along the top and bottom, labs at the four outer corners, two central cabin blocks, four entry or exit points. The floor is close to symmetric under a half turn, so it has look-alikes within a floor as well as across floors.
- Room numbers carry the floor (CR 403, CR 503, CR 603); cabin names and wall infographics differ per floor. Plates read like "ISE - UG - CR 504".
- Stairs and lifts: all four entries are staircases; two lifts, one on each side, near the ends of the long middle corridor on the cabin side. The simulation keeps a simpler arrangement (one lift at the north entry, stairs at the other three); Step 6 maps the real ones.
- Not known yet: the ground-floor label and true dimensions (the simulation assumes a 60 m by 36 m floor).
- Data on the laptop: layout sketch `~/Downloads/Your paragraph text.png`; floor 5 corridor video and frames in `~/Projects/capstone/offline_pipeline/data/` (outside the repository; the `slam_output` there is a stub).

## 8. Machine facts (verified)
- **GPU server** (D-0077, D-0080): a college-owned workstation on the 7th floor of the PJ block, BMSCE campus, available until the project ends. Windows 11 Pro for Workstations (build 26200.9457); NVIDIA RTX PRO 4500 Blackwell 32 GB, compute capability 12.0, driver 596.51 (CUDA 13.2), also drives the display; Intel Xeon 636 (12 cores, 24 threads); 64 GB RAM. C: is a 954 GB NVMe drive holding the WSL disk (capped at 300 GB); D: is a 1.86 TB hard disk for backups only. WSL 2.7.14 with Ubuntu 24.04.5 (`Ubuntu-24.04`, user `beliefnav`, 48 GB RAM, 20 threads, 16 GB swap, mirrored networking); Docker Desktop 4.93.0 is installed and unused. Access: Chrome Remote Desktop; the team has admin rights. Campus address 10.127.10.230 (not known whether it is fixed). The college filter blocks Tailscale and `raw.githubusercontent.com`; PyPI, the PyTorch index, Hugging Face, GitHub and its releases, astral.sh, Ubuntu and Anthropic hosts work, and `cloudflared` reaches Cloudflare (E-05-06). Every installed version is in `versions.md`.
- **Laptop:** Fedora 44, Ryzen 7 7735HS (16 threads), 12 GB RAM (about 7 GB usually free), 8 GB swap, about 285 GB free disk. git 2.56, gh 2.97, uv 0.12.21, Node 22.23, Docker 29.9, ImageMagick 7.1. Android Studio 2026.2.1 in `~/.local/opt/android-studio`; Android SDK in `~/Android/Sdk`. System Java is 27-ea (not used for builds). Long CPU runs reach 93 to 95 C on one core: use `tools/thermal-guard.sh`, keep the lid open and the charger in. The optional `llm` group (CPU torch, transformers) and two small development models (1.4 GB in `~/.cache/huggingface`) are installed; run them with `HF_HUB_OFFLINE=1 uv run --group llm ...`.
- **Phone:** Samsung Galaxy A56 5G (SM-A566E), Android 16, Exynos 1580, 8 GB RAM, ARCore 1.56 with Depth API, no barometer. Camera: back camera, 30 fps, 1920x1080 texture, CPU image up to 1920x1080 (E-04-01). ARCore frame times use the boot clock, like the IMU (D-0071). IMU at 250 Hz with the high-rate permission. Skin throttling starts at 38 to 42 C; it reached SEVERE after about 20 minutes of camera use while charging (E-04-05). Wi-Fi scan throttling is still on (turn it off for capture mode). Over USB: `adb shell svc power stayon usb` keeps it awake; instrumented test runs uninstall the app unless `-Pandroid.injected.androidTest.leaveApksInstalledAfterRun=true` is given, which would delete its sessions.

## 9. Working rules in one paragraph
Pause only at the start and close of each step (D-0029). Ask for anything that is the team's decision. Commit after every finished sub-task with a Conventional Commit and no co-author lines; during Step 5 also push after each sub-task. No em dashes or emoji anywhere. Check `tools/sysmon.sh` before heavy work, and `tools/server-health.sh` on the server. Keep this file current whenever a session might end.

## 10. Notes from the laptop session (2026-10-13)
- **Product brief:** `PRODUCT.md` (`096a3a3`, `95129f6`, and the improvement ideas in its section 12). The team still picks which ideas join the MVP; Claude suggested ideas 1 to 3 (destination QR codes, a map and pocket mode besides AR, coverage feedback for map makers), with idea 5 (a help-desk baseline at BMSCE) started on the campus visits.
- **Project website:** a first version was built and deleted at the team's request. It is redone after the project, with real photos, app recordings and building results.
- **Campus visit on 2026-10-14:** the network test passed (section 2, D-0081, E-05-09); the benchmark app was rebuilt and installed on the A56. The capture tests move to 2026-10-15. The write-up (D-0081, the Tailscale documents, the health check and `tools/t5-logger.sh`) was done in the laptop session with the team's agreement, after a pull.
- **Working with two sessions:** the laptop only adds new files or appends to the end of this file, then pulls with rebase before pushing, so the server session's work is never overwritten.

## 11. Campus day 2026-10-15: field tests and Step 6 scans (D-0099)
The team chose floors 5 and 6, everything on one day, two people, scanning approved. One person scans; the other keeps a log sheet (session type, start time, floor, T7 times, notes) and keeps the path clear.
- **Bring:** the A56 at 100% and cool, the laptop and its charger, the USB cable, a power bank, masking tape (start marks), a 5 m tape measure (T3), the log sheet.
- **Setup on USB (about 15 min):** `adb shell settings get global wifi_scan_throttle_enabled` prints 0; `adb shell df -h /sdcard` shows at least 60 GB free; mobile data off; on BMS_Students; auto-rotate locked, brightness high; `tools/t5-logger.sh start 32400` (9 h). Never run `connectedDebugAndroidTest` (it uninstalls the app and its sessions). Tape a start mark in each floor's main corridor and in each floor 5 lift lobby.
- **Rules for every session:** start with the phone cool and unplugged; tap the floor number in the first seconds (a late tap left 37% of the 2026-10-11 test session unlabelled); rest 15 to 20 min after any session over 15 min; charge only at lunch.
- **Order:**
  1. 09:00 Floor 5, Mapping (S1), about 30 min: every corridor both ways at about 0.8 m/s, a slow 360 degree turn at each junction, door and POI, labs where allowed; start and end at the tape mark. This is also the 30-minute capture test and the pilot.
  2. Pull and validate it on site (below). Any FAIL: stop, fix the cause, redo. If the phone overheats, split each S1 into two halves of about 15 min with a rest between.
  3. T1 soak, 30 min (Developer, Soak test), through floors 4 to 7, the stairwells and a lift ride, for T5.
  4. Floor 6, Mapping (S1), as step 1.
  5. Four Stair bridge sessions, one per staircase: start 15 m into the floor 5 corridor, Stairs start, climb, Stairs end, Set floor 6, walk 15 m in. Walk back down between sessions without recording.
  6. Four Lift lobby sessions (two lifts on two floors): tap Lift door at the doors; do not record inside the car.
  7. Test session for T8 and the drift across a ride: from the floor 5 lobby mark, Lift door, ride to 6, Set floor 6, walk the lobby, ride back, end on the start mark.
  8. Test session for T7: lower the phone 10 s, pocket 20 s, pocket 30 s, raising it after each; the helper notes the times.
  9. Test session at seated height on one corridor (phone at about 1.1 m, both ways) for the wheelchair mode (S6.2).
  10. T3 OCR at 0.5, 1, 2, 3 and 4 m from a door plate, then Save; then the TalkBack walk-through.
  11. After 15:30: Held out (S2) on floor 5, rest, then S2 on floor 6, about 15 min each, same route, faster.
  12. `tools/t5-logger.sh stop`, `pull`, `summary FILE`; `tools/pull-device-reports.sh`; `tools/pull-sessions.sh`.
- **Validate on the laptop:** `cd server && ../tools/thermal-guard.sh uv run --with opencv-python==5.0.0.93 beliefnav-map validate ~/bn-data/sessions/session_ID` (about 26 s per 5 min of recording, on 6 cores); the report lands in `SESSION/validation/`.
- **Space:** about 230 MB per minute on the recording path, about 40 GB for the day; pull after each batch. Upload to the server later (D-0094).
- **For the server session (Step 7):** `beliefnav-map` imports OpenCV (`validate.recording_sharpness`) but gets it only through hloc in the `gpu` group; declare `opencv-python==5.0.0.93` in `server/mapping/pyproject.toml`, with rows in `versions.md` and `THIRD_PARTY.md`.
- **Afterwards:** T4 and T9 tools on the new sessions, rows E-04-06 onward, the G1 entry, the T5 result in E-05-09 or a new row, then `/step-start 6`.

### Progress on 2026-10-15 (laptop session, on site)
- **Floor 5, Mapping (S1):** `session_20261015T065300Z-SM-A566E`, 12:23 to 12:50 IST, 27.0 min, 7.68 GB, validation PASS on all nine checks. 264 dropped frames (longest gap 267 ms), no tracking loss, thermal status at most 2. One tap fixed on site (`corrections.json`, original kept in `annotations.original.jsonl`): a Stairs end pressed by mistake became Stairs start. ARCore path about 442 m; it ends 2.3 m from the start mark and 1.6 m higher (vertical drift).
- **Floor 6, Mapping (S1):** `session_20261015T084619Z-SM-A566E`, 14:16 to 14:39 IST, 22.9 min, 6.48 GB, pulled and validated at 14:50: WARN only for depth lag (one of 6803 depth images 267 ms late, limit 200 ms), the other eight checks PASS. 81 dropped frames (0.20%, longest gap 467 ms), 2 tracking losses (longest 1.1 s), floor 6 tapped at the start (100% of frames labelled), sharpness p20 115. 21 taps: 2 floor, 6 lift door, 7 stairs start, 6 POIs (sitting area, Department of Internet of Things, three notice boards, drinking water). ARCore path about 517 m over 91 m by 65 m, ending 0.74 m from the start mark. Its height rose about 1 m over the first 15 min and came back in the last minute, when ARCore relocalized at the start.
- **For Step 7 and the belief:** ARCore height drifts by about 1 m over a 15 to 25 min floor walk on both floors. The reconstruction does not depend on it, but a floor change read from VIO height must look for a step of about 3.5 m within a minute, not a slow rise.
- **T5 logger:** started at 12:08, last sample at 12:19:25 (254 samples), not running since; the cause is not confirmed. No T5 data covers either scan.
- **T1:** the phone has no T1 report from today (the last is from 2026-10-11).
- **Still on the phone:** four short sessions from 12:16 to 12:21 (`20261015T064636Z`, `064913Z`, `065016Z`, `065108Z`, 27 KB to 119 MB), pulled with the rest at the end of the day. Phone at 14:42: battery 49%, 36.7 C, 145 GB free.
- **Stair bridges, floor 5 to 6 (pulled and validated at 15:21):** five sessions, every one WARN and none FAIL. Headings and times from the operator: `093337Z` 15:03, 10 degrees N, 80 s; `093608Z` 15:06, 177 S, 58 s, recorded on the JPEG path, not MP4; `093835Z` 15:08, 98 E, 63 s; `094104Z` 15:11, 8 N, 56 s; `094354Z` 15:14, 3 N, 59 s. Each has floor 5, Stairs start, Stairs end and floor 6 taps. The climbs measure 3.54 to 3.64 m (median 3.57 m), so the floor-to-floor height is about 3.57 m. The floor label WARN in all five is the few seconds between Stairs end and Set floor 6. `094104Z` was started as Mapping (S1) and relabelled Stair bridge on the laptop (`corrections.json`, original kept in `session.original.json`). Two tracking losses, both mid-climb with INSUFFICIENT_FEATURES (1.5 s in `093337Z`, 2.3 s in `094104Z`); the climb heights stay consistent, so ARCore resumed in the same frame. `093835Z` and `094104Z` have many late depth images (130 of 311, 91 of 266). `094339Z` (15:13, 2 MB) was stopped by mistake and is discarded; it is still on the phone. Which staircase each session covers is still to be confirmed with the team.
- **T5 logger dies on unplugging:** restarted at 14:55, last sample at 15:02:21, just before the first stair session; the first run ended at 12:19 the same way. An adb-started shell process does not survive the USB cable coming out on this phone, so T5 needs another method on a later visit (for example the app's own logging or wireless debugging).
- **Lifts run odd and even (team, on site):** a lift ride from an odd floor to an even floor is not possible, so there is no lift path between floors 5 and 6. Which lift serves which floors, the shared floor (if any) and the hours are being asked. The T8 lift ride cannot be 5 to 6.
- **Staircases and lifts, corrected by the team on site (section 7 is out of date and is fixed in the day's write-up):** floors 5 and 6 have **five** staircases; the five stair bridges cover one each, told apart by the start heading and time above. Each side of the middle corridor has a lobby with **two** lifts, one serving odd floors and one serving even floors, so four lifts per floor, of which two stop on any given floor (the odd ones on 5, the even ones on 6). No lift joins floors 5 and 6. Still to ask: whether both lifts stop at a shared floor (such as the ground floor, for a wheelchair route from 5 to 6) and whether the rule holds all day. Lift lobby sessions: one per lobby per floor (four), with a Lift door tap and a POI note ("odd lift" or "even lift") at each door. T8 rides the odd lift from 5 to 7 and back.
- **Lift lobby sessions dropped (team, 15:30):** no lift joins floors 5 and 6, and both S1 scans already walked both lobbies with Lift door taps at every door (floor 5: 5 taps, floor 6: 6 taps). The app tells users that floors 5 and 6 are joined by stairs only. This departs from `docs/08 §2` item 3 (a lobby session per lift per floor) and goes into a decision in the day's write-up. Still needed from the team: which door in each lobby is the odd lift. T8 (odd lift, 5 to 7 and back) moves after the S2 scans or to a later visit.
- **S2 moved to the next campus visit (team, about 15:35):** both floors, ideally at a different time of day. `docs/08 §2` item 4 prefers S2 on a different day anyway. S2 feeds S7.10 (localizability) and the held-out evaluation only; the Step 7 rework, the two-floor build and G3 run on today's S1 and stair bridges. Also dropped today, at the team's request: the seated-height session (wheelchair mode, S6.2).
- **T3 OCR (15:39, report `t3-SM-A566E-20261015-100937.json` in `~/bn-data/device/SM-A566E/`):** plate "ISE -UG- CR 502", target `502`. The high-resolution path read it 10 of 10 at every distance from 0.5 to 4 m (median 58 to 68 ms); the VGA path 10 of 10 up to 3 m and 3 of 10 at 4 m (it reads "502" as "S02"). Reach: high resolution at least 4 m, VGA 3 m. The distances were paced by the operator, not taped, so each may be off by some tens of centimetres. The pass criterion (`docs/17` T3: high resolution reads a plate across a corridor) holds either way.
- **Pulled at 15:45:** the four short morning sessions (`064636Z`, `064913Z`, `065016Z`, `065108Z`) and the two partial T5 logs (`~/bn-data/experiments/t5/bn_t5_20261015_120845.tsv`, 10.7 min, no failures, connect p50 17 to 31 ms; `bn_t5_20261015_145500.tsv`, 7.3 min, one 21 s dead zone). Both were taken with the phone on the cable, so they are not a T5 walk.
- **No mapping visits after today (team, about 15:50).** So S2 on both floors runs today after all, and with it the items that need the building: tape-measured spans for the scale check (`docs/08 §4.6`, two per floor, P2.3 needs under 1% scale error), the T8 lift ride for the drift across a ride (S6.4, odd lift 5 to 7 and back), the odd or even label of each lift door, and photos of the posted escape route plans. T1, T7, the TalkBack walk-through and T5 are phone tests, not map work, and can run on any later day.
- **S2 floor 5, first part:** `session_20261015T101752Z-SM-A566E`, 15:47 to 15:52 IST, 4.8 min, 1.38 GB, operator sb, validation PASS on all nine checks (35 dropped frames, no tracking loss). Path 211 m against 440 m for S1. Rotated onto the S1 track (best yaw 206 degrees, 93% of S2 within about 1.5 m of S1), it leaves 44% of the S1 track more than about 4 m away: the HPE spot, two staircases and the area S1 walked in its last 10 minutes (notice boards, the fire extinguisher and drinking water, a shoe rack). A second short S2 covers those.
