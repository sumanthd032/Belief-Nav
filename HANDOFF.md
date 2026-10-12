# Handoff

**To continue in a new Claude Code session:** open Claude Code in this repository and say **"Read HANDOFF.md and continue."** `CLAUDE.md` loads the rules automatically.

Last updated: 2026-10-12 (Step 5: all sub-tasks done except S5.6, which waits for the campus test)

---

## 1. Where we are
| Item | State |
|---|---|
| Current step | **Step 5 (GPU server), started 2026-10-12.** Decisions at the start: D-0077 (the college Blackwell workstation), D-0078 (Claude Code runs on the server), D-0079 (fine-grained GitHub token), D-0080 (Blackwell software and sizes), D-0081 (network path, Proposed: the team is asking the guide) |
| Carried from Step 4 | The A56 field tests, at the next college visit (D-0072) |
| Steps done | Step 0 (D-0030), Step 1 (D-0043), Step 2 (D-0051), Step 3 (D-0058), Step 4 (D-0073) |
| Audit | Steps 0 to 4 checked and corrected on 2026-10-11 (D-0074): four code fixes, one new measurement (E-02-07), document fixes; pushed, CI green |
| Repository | `~/Projects/Belief-Nav`, GitHub `sumanthd032/Belief-Nav` (private) |
| Research archive | `~/Projects/Capstone-Project`, GitHub `sumanthd032/BeliefNav-research` (private, read-only) |

## 2. What exists now
- Documents: `PROJECT.md`, `ARCHITECTURE.md`, `STEPS.md`, `DECISIONS.md` (D-0001 to D-0081), `UX.md`, `EXPERIMENTS.md` (E-02-01 to E-04-05, with E-02-07), `PRIVACY.md`, `THIRD_PARTY.md`, `SERVER_REQUIREMENTS.md`, `versions.md`, `README.md`, `CLAUDE.md`; teaching notes `docs/notes/step-00.md` to `step-04.md`.
- Specs: `docs/specs/` (docs/02 to docs/17 except 14, whose decisions are in `DECISIONS.md`).
- Kotlin (`apps/android`): pure JVM modules `core-contracts`, `core-frames`, `core-map`, `belief`, `routing`, `active`, `decision`, `replay` (the phone engine and its replay runner, D-0023); Android modules `app` (screens, themes, feedback, demo walk, capture, study and device-test screens), `ar` (ARCore session, capture paths, device tests T1 to T3) and `capture` (the session recorder).
- Python (`server`, uv workspace): `beliefnav_core` (frames, schemas, configs, calibration), `beliefnav_sim` (synthetic PJ buildings, session simulator, need world), `beliefnav_eval` (Step 2 and 3 evaluations, T4 and T9 analyses), `beliefnav_need` (the need engine), `beliefnav_api` (FastAPI `/v1/need`, `/v1/verify`, `/healthz`).
- Contracts and fixtures: `schemas/` (JSON Schemas 1.1.0, capture 1.3.0, study 1.0.0, and `api/v1/openapi.json`), `fixtures/` (frames, configs, payloads, buildings, event logs).
- Reports: `server/eval/reports/step02.md`, `step03.md`, `step03_llm.md`, `step04_t4.md`, `step04_t9.md`; raw outputs in `~/bn-data/experiments/`, device reports in `~/bn-data/device/`, capture sessions in `~/bn-data/sessions/`.
- Tooling and CI: `tools/` (style check, hooks, sysmon, thermal guard, report and session pull tools), `.github/workflows/ci.yml` (style, commit messages, Python and Kotlin suites, Android app build).

## 3. Next action
**Next action:** S5.6 (network, P0.4) after the team's direct campus Wi-Fi test from the 5th floor; then close Step 5. S5.9 is done (D-0089, docs/06 §2.7): every route but `/healthz` needs a per-device `X-API-Key`; keys are issued and revoked with `python -m beliefnav_api.keys` (setup skill F5) and stored hashed in `~/.config/beliefnav/api-keys.json`; no device key is issued yet (only a revoked self-test key). S5.7 is done (`tools/server-health.sh` and the `server-health` skill, read-only; all checks pass) and S5.8 is done (`versions.md`). S5.5 is done apart from the inbound firewall rule for 8443, which waits for the network decision (D-0081): linger is on, and the Windows task "BeliefNav WSL keep-alive" (made by the team as administrator, action from setup skill F4) runs `sleep infinity` in Ubuntu from sign-in (checked 2026-10-12: task Running, `pgrep -a -x sleep` shows it). S5.5 state (D-0088, E-05-05): `beliefnav-vllm` (FP8, 127.0.0.1:8001) and `beliefnav-api` (TLS on 8443) run as systemd user services from `server/deploy/`; certificate in `~/.config/beliefnav/tls`, app pin `sha256/biLf1SgH2N1Vd4ZfZ2lWrDMo3DTy5sDz7oP8DmwVwHM=`; the fitted need state is cached in `~/bn-data/models/need-fitted`. S5.4 is done (E-05-03, D-0085, D-0086 FP8 resident, D-0087 calibrator clip to fix before Step 12). vLLM here needs `~/.config/beliefnav/vllm.env` (`VLLM_USE_DEEP_GEMM=0`, `VLLM_USE_FLASHINFER_SAMPLER=0`). Hugging Face downloads: `HF_HUB_DISABLE_XET=1` and `hf download --max-workers 1`. GPU commands use `~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu ...`; `.claude/settings.local.json` on the server allows `uv lock`, `uv sync` and `uv run`.
- **If you are Claude on the server** (the repository is at `~/beliefnav` inside WSL): S5.6 waits for the campus test; then close Step 5. On the server always sync with `uv sync --group gpu` (a plain `uv sync` removes the CUDA torch). Commit after each finished piece and keep this file current. The laptop session stays idle meanwhile (D-0031).
- **Pushes during Step 5 (team, 2026-10-12):** push to `origin main` after each finished sub-task until the step closes, so the work is backed up off the college machine.
- **Network (D-0081, still Proposed):** the guide approved a VPN or tunnel from this PC on 2026-10-12. The quick-tunnel test passed but adds 300 to 500 ms per request (E-05-06); Zero Trust (option 3b) is deferred for lack of a payment card. Next: the direct campus Wi-Fi test from the 5th floor. No inbound rule for 8443 before S5.9 (per-device API keys, D-0089).
- **If you are Claude on the laptop:** the server session holds the step; do not start other work. Run `git pull` before anything else.
- GitHub tokens on the server (D-0079): two fine-grained tokens, made on the day of part B and valid for 90 days. Made 2026-10-12; both expire on **2027-01-10** (90 days, as D-0079 planned). Before that date the team makes new tokens and replaces them in `~/.git-credentials` and `gh auth login`.

Two things move independently:
1. **Step 5 network (S5.6)** waits for the guide's answer (D-0081). Tailscale is blocked on purpose by the college network; no workarounds without permission. The direct campus test (phone on campus Wi-Fi to `http://10.127.10.230:8000`) needs a campus visit or a teammate on campus.
2. **Step 4 field tests on the A56** at the next college visit (D-0072), before Step 6 starts. First install a fresh benchmark build, because capture sessions now record each depth image's own time (`depth_t_ns`, D-0074): `cd apps/android && ./gradlew :app:assembleBenchmark`, then `~/Android/Sdk/platform-tools/adb install -r app/build/outputs/apk/benchmark/app-benchmark.apk` (with `-r` the app's sessions stay on the phone). In Developer options turn Wi-Fi scan throttling off; start each test with the phone cool and unplugged.
   - T1: Developer, Soak test (T1), 30 min, walk the corridors holding the phone up.
   - T3: Developer, OCR test (T3), a door plate's text, Read here at 0.5, 1, 2, 3 and 4 m, then Save.
   - T7: Capture mode, Test session: walk, lower the phone 10 s, pocket 20 s and 30 s, raising it after each.
   - T8: Capture mode, Stair bridge (Stairs start and end taps, Set floor on arrival) and Lift lobby (Lift door taps) sessions.
   - A 30-minute Mapping (S1) capture with no dropped frames; check `gl_work_ms_p95` in its summary if any drop.
   - A TalkBack walk-through of the main flow.
   Afterwards: `tools/pull-device-reports.sh`, `tools/pull-sessions.sh`, the T4 and T9 tools on the sessions, rows E-04-06 onward in EXPERIMENTS.md, and a G1 entry in DECISIONS.md.

### Step 4 result (D-0073)
| Sub-task | State |
|---|---|
| S4.1 to S4.7, S4.9 | done |
| S4.8 Device tests | T2, T4, T9 pass (E-04-02 to E-04-04); home soak check E-04-05; T1, T3, T7, T8, the 30-minute capture and TalkBack carried (D-0072) |

Notes:
- Long CPU runs on the laptop reach 93 to 95 C on one core. Run them through `tools/thermal-guard.sh` (pauses at 90 C), keep the lid open, and use the charger.
- The optional `llm` group (PyTorch CPU, transformers) is installed in `server/.venv`; the two development models are in `~/.cache/huggingface` (1.4 GB). Run CPU-model scripts with `HF_HUB_OFFLINE=1 uv run --group llm ...`.
- Device tests over USB: the phone locks after 60 s; `adb shell svc power stayon usb` keeps it awake while plugged in (set it back with `svc power stayon false` afterwards). Instrumented test runs uninstall the app unless `-Pandroid.injected.androidTest.leaveApksInstalledAfterRun=true` is given, which would delete sessions on the phone.

## 4. Open questions for the team
| Question | Why it matters | Needed by |
|---|---|---|
| Capstone review and submission dates (the team will decide as the work moves on) | The plan may need an earlier demonstration (`STEPS.md`, Calendar) | When known |
| Does the server PC switch itself back on after a power cut, or does someone press the button? | Services must restart on their own | Step 5 |
| Date of the next college visit for the A56 field tests (D-0072) and the campus network test (phone on campus Wi-Fi to the server). The team is off campus for about three days from 2026-10-12; a teammate on campus could do the network test with any phone | Step 6 cannot start before the field tests pass; the network path decides how the phone reaches the server | Before Step 6 |
| Ten to twenty real need phrasings from the team (optional) | A sanity check of the prompt templates before Step 5 | Step 5 |
| PJ block: the ground-floor label and rough corridor lengths (D-0061) | Step 6 needs them | Step 6 |

Answered on 2026-10-12: the GPU server is the college workstation in section 6; the team has admin rights; a 300 GB cap on C: for the project. Tailscale was accepted, then found blocked by the college network.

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
- GPU server (from the team on 2026-10-12, to be recorded in S5.1): a college-owned workstation on the 7th floor of the PJ block (BMSCE campus), available to the team until the project ends, always on except during power cuts. Windows 11 Pro for Workstations, build 26200.9457. GPU NVIDIA RTX PRO 4500 Blackwell, 32 GB (32623 MiB), driver 596.51 (CUDA 13.2), WDDM mode, also drives the display (about 0.7 GB used by the desktop). CPU Intel Xeon 636, 12 cores, 24 threads. RAM 64 GB. Disks: C: Samsung NVMe SSD, 954 GB, 655 GB free (the WSL system and all working data go here, capped at 300 GB, which can be raised later); D: WD Blue SATA hard disk, 1.86 TB, 1.79 TB free (backups only). WSL 2.7.14, kernel 6.18.33.2-2; the only distribution is `docker-desktop` (Docker Desktop is installed). Access: Chrome Remote Desktop; the team has admin rights. Network: the college filter blocks Tailscale on purpose (2026-10-12: Tailscale 1.104.1 installed on the server could not sign in; the firewall drops TLS connections by server name to controlplane.tailscale.com while login.tailscale.com on the same address loads). D-0003 assumed Tailscale, so Step 5 records a network decision. A direct campus-network test (phone on campus Wi-Fi to the server's LAN address) is pending. Campus LAN address 10.127.10.230 (not known whether it is fixed); the other addresses on the server are an unplugged adapter and the WSL and Docker virtual switches. Reachable from the server on 2026-10-12: PyPI and files.pythonhosted.org, download.pytorch.org, huggingface.co and the Hugging Face Xet storage host, github.com and its release downloads, astral.sh, archive.ubuntu.com, api.anthropic.com. Blocked: raw.githubusercontent.com (timeout), which `wsl --install` uses for its distribution list. A real Hugging Face model download is still to be checked in S5.2.

## 7. Working rules in one paragraph
Pause only at the start and close of each step (D-0029). Ask for anything that is the team's decision. Commit after every finished sub-task with a Conventional Commit and no co-author lines. No em dashes or emoji anywhere. Check `tools/sysmon.sh` before heavy work. Keep this file current whenever a session might end.
