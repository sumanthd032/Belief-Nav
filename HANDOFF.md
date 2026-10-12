# Handoff

**To continue in a new Claude Code session:** open Claude Code in this repository and say **"Read HANDOFF.md and continue."** `CLAUDE.md` loads the rules automatically.

Last updated: 2026-10-12 (Step 5 closed, D-0091; the network test is carried to the campus visit, D-0090)

---

## 1. Where we are
| Item | State |
|---|---|
| Current step | **Step 5 closed 2026-10-12** (report D-0091). Next, as the team decided: the need calibrator fix (D-0087), then `/step-start 7` early, while Step 6 waits for the campus visit |
| Carried to the campus visit | The A56 field tests (D-0072) and the Step 5 network test S5.6 (D-0090); both must pass, or have a recorded fallback, before Step 6 |
| Steps done | Step 0 (D-0030), Step 1 (D-0043), Step 2 (D-0051), Step 3 (D-0058), Step 4 (D-0073), Step 5 (D-0091) |
| Where Claude runs | On the GPU server inside WSL (D-0078), repository at `~/beliefnav`. The laptop session stays idle while the server session holds the step (D-0031); on the laptop the repository is `~/Projects/Belief-Nav`, so run `git pull` there first |
| Repositories | GitHub `sumanthd032/Belief-Nav` (private); research archive `sumanthd032/BeliefNav-research` (private, read-only), cloned on the server at `~/beliefnav-research` |
| Pushes | Push to `origin main` after each finished sub-task (team, 2026-10-12, for Step 5 and the work that follows). Everything so far is pushed and CI is green |

## 2. Next action
**After the team has read the Step 5 summary:**
1. **Fix the need calibrator (D-0087), now rather than before Step 12** (team, 2026-10-12): the vLLM backend returns log P(Yes) - log P(No) straight from the log-probs; the fused model is kept only where it beats the log-odds-only calibrator on held-out needs; the name-found pairs get a simpler or pooled model and a test that their ranking is no longer inverted; the Step 3 behaviour stays selectable or is re-run; E-03-05 and E-05-04 re-run under the exchangeable and the phrasing split with reliability and ECE tests. Record the plan change, new experiment rows, commit and push.
2. **`/step-start 7` early, as a plan change** (team): S7.1 to S7.8 on public data (hloc demo, a small InLoc or LaMAR subset), the three A56 capture sessions from Step 4 and the PJ 5th-floor corridor video; S7.9, S7.10 and gate G3 wait for the Step 6 scans. Ask the team how to bring the laptop data (`~/bn-data/sessions`, about 1.5 GB, and the corridor video, 79 MB plus 343 frames) to the server. Present the plan and every question before any code.

**At the next campus visit: S5.6, the network path (P0.4, D-0081 Proposed, carried by D-0090).** Run the direct campus Wi-Fi test from the 5th floor of the PJ block; the server is on the 7th floor. The plan to agree beforehand:
1. **Inbound rule (team, administrator PowerShell on Windows).** Open TCP 8443 in the Hyper-V firewall for the WSL VM. The default inbound action is Block, so nothing outside the server reaches it today. S5.9 (per-device API keys) is done, so the rule is allowed for the test; agree its scope (the campus range, or any address) with the team. `tools/server-health.sh` reports the rule as WARN while it exists.
2. **A device key (Claude).** `python -m beliefnav_api.keys issue --device galaxy-a56-team` (setup skill F5); hand it over privately. No device key exists yet, only a revoked self-test key.
3. **The test (team, on the 5th floor).** A phone on campus Wi-Fi with mobile data off opens `https://10.127.10.230:8443/healthz`; the browser warns about the self-signed certificate, which is expected, and `/healthz` needs no key. Then the T5 connectivity map (`docs/17` T5: round-trip p50 at most 80 ms) and the laptop to server upload rate.
4. **Record** the result as E-05-07, settle D-0081, update the documents that still name Tailscale (listed in D-0081), and supersede the Tailscale part of D-0003.

If campus Wi-Fi cannot reach the server: option 2 (a rule from college IT) or the tunnel options in D-0081. The guide approved a VPN or tunnel from this PC on 2026-10-12. A Cloudflare quick tunnel works but adds 300 to 500 ms per request (E-05-06); Zero Trust (option 3b, our TLS end to end) is deferred until the team has a payment card. No workarounds of the college filter without permission.

Step 6 starts only after this test and the Step 4 field tests pass, or have a recorded fallback (D-0072, D-0090).

**Independently, the A56 field tests (Step 4, D-0072)** at the next college visit, before Step 6. On the laptop first install a fresh benchmark build, because capture sessions now record each depth image's own time (`depth_t_ns`, D-0074): `cd apps/android && ./gradlew :app:assembleBenchmark`, then `~/Android/Sdk/platform-tools/adb install -r app/build/outputs/apk/benchmark/app-benchmark.apk` (with `-r` the app's sessions stay on the phone). In Developer options turn Wi-Fi scan throttling off; start each test with the phone cool and unplugged.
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
| S5.6 Network (P0.4) | carried to the campus visit (D-0090) | D-0081 (Proposed), E-05-06 |
| S5.7 Health check | done: `tools/server-health.sh` and the `server-health` skill (read-only) | |
| S5.8 Versions | done | `versions.md` |
| S5.9 API keys | done: `X-API-Key` on every route but `/healthz`, hashed store, issue and revoke tool | D-0089, `docs/06 §2.7` |

Open follow-ups:
- **Keep-alive stopped (found at the Step 5 close, 18:36 UTC).** The task's hidden PowerShell ended with 0xC000013A (closed as if by Ctrl+C or a closing console, cause unknown, perhaps a remote-desktop sign-out) and the task does not restart it. WSL stays up for now only while a terminal holds it. Fix (team, administrator PowerShell): make the action loop, `while ($true) { wsl.exe -d Ubuntu-24.04 --exec sleep infinity; Start-Sleep 10 }`, then start the task; `tools/server-health.sh` must show keep-alive PASS.
- **Need calibrator (D-0087), next (team).** The clip of P(Yes) at 1e-6 in `calibrate.features` ties half of the 8B model's pairs (AUROC 0.967 unclipped, 0.928 clipped); the fused model ranked the 118 name-found pairs backwards in one run (AUROC 0.12). Fix: log-odds straight from the log-probs, a held-out check of the fused model against the log-odds-only calibrator, explicit handling of name-found pairs; re-run E-03-05 and E-05-04.
- **Harmless warning** in `need/src/beliefnav_need/planner.py:109`: a multiply over an `np.empty` array can meet `0 * inf` in cells that the next line overwrites; it shows up only now and then in the full test run. A one-line cleanup (`np.errstate` or masking first).

## 4. The server in practice
- **Health:** `tools/server-health.sh` (or the `server-health` skill): one PASS, WARN or FAIL line per check, about 5 seconds; all checks pass on 2026-10-12. `tools/sysmon.sh` works here too (no CPU temperature in WSL; it watches the GPU temperature).
- **Services:** `beliefnav-vllm` (vLLM 0.31.0, `Qwen/Qwen3-VL-8B-Instruct-FP8`, 127.0.0.1:8001 only) and `beliefnav-api` (`beliefnav_api.serve`, HTTPS on 0.0.0.0:8443). Unit files in `server/deploy/systemd/`, installed by `server/deploy/install-services.sh`. Logs: `journalctl --user -u beliefnav-api -u beliefnav-vllm -f`. A restart of the API loads the fitted need state from `~/bn-data/models/need-fitted` in seconds; a change to the fit settings refits for about 11 minutes.
- **After a reboot or power cut:** someone signs in once over Chrome Remote Desktop; the Windows task "BeliefNav WSL keep-alive" starts WSL (a hidden PowerShell running `wsl.exe ... sleep infinity`), linger lets systemd start both services. Run the health check about 3 minutes later.
- **Certificate:** self-signed, `~/.config/beliefnav/tls/` (key mode 600), valid until 2029-10-11; the app pins `sha256/biLf1SgH2N1Vd4ZfZ2lWrDMo3DTy5sDz7oP8DmwVwHM=`. A new certificate means a new app build.
- **API keys:** `~/.config/beliefnav/api-keys.json` (hashes only, mode 600). Issue, list, revoke: `python -m beliefnav_api.keys ...` (setup skill F5).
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
| Date of the campus Wi-Fi test from the 5th floor, and who runs it | S5.6 and the Step 5 close | Step 5 close |
| Scope of the inbound rule for 8443 for that test (campus range or any address) | It exposes the API, now behind TLS and per-device keys | Before the test |
| Date of the next college visit for the A56 field tests (D-0072) | Step 6 cannot start before they pass | Before Step 6 |
| Does the server PC switch itself back on after a power cut, or does someone press the button? (check the BIOS power-on setting at the next visit) | The services restart on their own only once Windows is up and someone signs in | Soon |
| Capstone review and submission dates | The plan may need an earlier demonstration (`STEPS.md`, Calendar) | When known |
| PJ block: the ground-floor label and rough corridor lengths (D-0061) | Step 6 needs them | Step 6 |
| Ten to twenty real need phrasings from the team (optional) | A check of the prompt templates on the server model | Step 12 |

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
