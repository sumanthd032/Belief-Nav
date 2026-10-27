# 11: What System You Need (Hardware, Software, Network, Accessories)

This answers "what kind of system is needed to do this project". It is tailored to what the team has:
- a **Samsung Galaxy A56 5G**;
- a **college GPU workstation** on the BMSCE campus (NVIDIA **RTX PRO 4500 Blackwell 32 GB**, Windows 11 Pro for Workstations), reached through Chrome Remote Desktop (D-0077);
- a dev laptop with a **Ryzen 7 7735HS + Radeon 680M iGPU + 12 GB RAM**.

Step 5 of `STEPS.md` turns the setup of the GPU machine into a Claude Code skill (`.claude/skills/setup-server/`). The minimum and preferred specifications for that machine are in `SERVER_REQUIREMENTS.md`. This document gives the requirements and the reasons behind them.

---

## 1. Summary

| Role | What | Status |
|---|---|---|
| **GPU server ("edge")** | College workstation: **RTX PRO 4500 Blackwell 32 GB**, Intel Xeon 636 (12 cores / 24 threads), **64 GB RAM**, Windows 11 Pro for Workstations. The server stack runs in **Ubuntu 24.04 on WSL2** (D-0077, D-0080) | Confirmed. The WSL disk lives on the 954 GB NVMe drive, capped at 300 GB (§2.6) |
| **Phone (user + scanner)** | Samsung Galaxy A56 5G: ARCore yes, Depth API yes, **barometer no**, Android 15+ | Have it. The design does **not** need a barometer |
| **Dev laptop** | Coding, Android Studio (the phone connects here by USB), docs, Chrome Remote Desktop to the server | Have it. RAM upgrade to 32 GB recommended (§4) |
| **Network** | Campus Wi-Fi (BMS_Students) straight to the server's campus address on port 8443 (§5, D-0081) | Works: 3 to 9 ms median round trip from the 5th floor of the PJ block (E-05-09) |
| **Raw-scan archive** | 4 TB external HDD on the laptop side (§2.6) | To buy |
| **Evaluation kit** | ~20 AprilTags printed on stiff board, laser distance meter, measuring tape, power bank | ~₹4-6k |
| **Optional** | One more ARCore phone of another brand (ideally with a barometer, e.g., a used Pixel) for cross-device generalization and a with/without-barometer ablation | Nice to have |

No paid LLM API is needed: all language and vision models run locally on the server GPU.

---

## 2. GPU server

### 2.1 The machine

| Part | Workstation | Project requirement | Verdict |
|---|---|---|---|
| GPU | RTX PRO 4500 Blackwell, 32 GB GDDR7, compute capability **12.0**; driver 596.51 (CUDA 13.2), WDDM; also drives the display | 24 GB minimum, 32 to 48 GB preferred (`SERVER_REQUIREMENTS.md`) | Fits all online models with one shared VLM and leaves about 10 GB spare (§2.3, D-0016) |
| CPU | Intel Xeon 636, 12 cores / 24 threads | 8 cores minimum, 16 preferred | Enough. Bundle adjustment, which is CPU-bound, runs slower than on more cores (docs/08 §10) |
| RAM | 64 GB | 32 GB minimum, 64 GB preferred | Give 48 GB to WSL2 (§2.4) |
| Disk | C: Samsung NVMe SSD, 954 GB, 655 GB free; D: WD Blue SATA hard disk, 1.86 TB, 1.79 TB free | 300 GB free on an SSD | WSL disk on C:, capped at 300 GB; D: for backups only (§2.6) |
| OS | Windows 11 Pro for Workstations, build 26200; WSL 2.7.14 | Linux toolchain | via WSL2 + Ubuntu 24.04 (D-0015, D-0077) |
| Access | Chrome Remote Desktop; the team has admin rights and is the only user of the Windows account | Always on, reachable by phone and laptop | Remote work goes through Chrome Remote Desktop. Phones on campus Wi-Fi reach the API directly (§5) |
| Network | Wired campus LAN, filtered. Reachable on 2026-10-12: PyPI, the PyTorch index, Hugging Face (with its Xet storage), GitHub and its release downloads, astral.sh, the Ubuntu archive, api.anthropic.com. Blocked: Tailscale's control server and `raw.githubusercontent.com` | Package and model downloads; a path for the phone | Downloads work; files hosted only on the blocked site are fetched elsewhere and copied in |

### 2.2 How the three machines work together
The phone never connects to the workstation by cable.

| Link | How | Used for |
|---|---|---|
| Phone ⇄ laptop | USB cable or wireless `adb` | Android Studio: install, debug, profile the app; copy scan sessions off the phone |
| Phone ⇄ server | HTTPS over the network path of §5 (campus Wi-Fi first) | Online queries: relocalization, need search, verification (≤ 1 query/s, ~40-60 KB each; docs/17 §3) |
| Team ⇄ server | Chrome Remote Desktop to the Windows desktop; Claude Code and terminals run inside WSL on the server (D-0078) | Setup, code, mapping jobs, model serving |
| Laptop ⇄ server data | The network path of §5 when on campus, or a USB drive copied in through Windows | Uploading scan sessions |

Android Studio stays on the laptop: it must see the phone over USB, and a remote desktop cannot.

### 2.3 GPU memory budget (32 GB)
One open **vision-language model serves both the language role** (need expansion, yes/no need scoring with log-probs) **and the vision role** (verification, captions) (D-0016). All online models stay resident at once. These figures are estimates and are measured in Phase P0:

| Resident model / data | Approx. VRAM |
|---|---|
| Windows desktop + remote-desktop session | ~0.7 GB (measured 2026-10-12) |
| CUDA contexts (API process + vLLM process) | ~0.5-1 GB |
| Global VPR model (DINOv2-B class, fp16) + activations | ~1-2 GB |
| ALIKED + LightGlue (batch of 8 pairs) | ~1-2 GB |
| Global descriptor DB (12k keyframes, fp16) | ~0.2 GB |
| VLM 7-8B weights, including the vision encoder | 8.8 GiB at AWQ 4-bit (the vision encoder stays bf16), 10.2 GiB at FP8 (Qwen3-VL-8B, measured, E-05-03) |
| vLLM KV cache + image activations (capped with `--gpu-memory-utilization`) | ~3-5 GB |
| **Total online** | **~12-21 GB of 32 GB** |

- **Cap vLLM explicitly.** By default vLLM reserves 90% of GPU memory. Run it with `--gpu-memory-utilization` 0.45 (about 14.3 GB) and images capped at 1,003,520 pixels (`--mm-processor-kwargs`); at 0.40 the FP8 checkpoint has no room for a KV cache (E-05-03, D-0085).
- **Mapping runs** (SfM, scene graph) stop the online services, or run at night. The caption stage of mapping uses the same vLLM server while the other jobs are stopped.
- **Speed.** The P3.1 target (p50 ≤ 150 ms server-side per fix) is kept. If it is missed, reduce the matched candidates per query (8 → 5) or the keypoints (2,048 → 1,024) and record the trade-off.

### 2.4 Platform: Windows 11 + WSL2
All project software runs inside **Ubuntu 24.04 on WSL2**. Windows only supplies the GPU driver, networking, remote access and uptime settings (D-0015, D-0080).

| Setting | Value | Why |
|---|---|---|
| NVIDIA driver | The **Windows** RTX PRO production driver, recent enough for the CUDA version of the PyTorch wheels (R580+ for `cu130`; 596.51 is installed). **Never install an NVIDIA driver inside WSL** | WSL2 uses the Windows driver through `/usr/lib/wsl/lib` |
| Driver model | `nvidia-smi` on Windows must show **WDDM**, not TCC | CUDA in WSL2 needs WDDM |
| Ubuntu install | The official Ubuntu 24.04 WSL image from Ubuntu's download site, installed with `wsl --install --from-file` | `wsl --install` reads its list of systems from `raw.githubusercontent.com`, which the college network blocks |
| `%UserProfile%\.wslconfig` | `memory=48GB`, `processors=20`, `swap=16GB`, `networkingMode=mirrored`, `dnsTunneling=true`, `firewall=true`; `[experimental] sparseVhd=true`, `autoMemoryReclaim=gradual` | Leaves 16 GB and 4 threads for Windows and the remote desktop. Mirrored networking lets a service in WSL answer on the Windows address. Docker Desktop shares this virtual machine and its limits |
| Distro location and size | The WSL virtual disk (`ext4.vhdx`) lives on C: (NVMe), capped at 300 GB. Never on D:, which is a hard disk | The virtual disk grows with data and does not shrink by itself |
| Data location | Repository and data **inside the Linux file system** (`~/beliefnav`, `~/bn-data`), never on `/mnt/c` | Access to Windows drives from WSL is many times slower |
| Inbound ports | One Hyper-V firewall rule, `BeliefNav-8443`, opens the API port (8443) to campus Wi-Fi (10.100.0.0/16) only (§5, setup skill F6) | Mirrored mode blocks inbound traffic by default |
| Keep-alive | A Task Scheduler task (`server/deploy/windows/keepalive-task.ps1`) runs one hidden loop of `wsl.exe -d Ubuntu-24.04 --exec sleep infinity`, started at log-on and checked every 5 minutes (one instance, no time limit) | WSL stops a distro when no Windows process holds it |
| Power / updates | Never sleep on AC power; Windows Update active hours set and updates paused around scan and study days; leave Chrome Remote Desktop by closing the session, never by signing out | Services stay up between remote-desktop visits |

**Disk-space check:** inside WSL, `df -h /` shows the virtual disk's maximum size, not the free space on the Windows drive. Check real free space from Windows (`Get-PSDrive -PSProvider FileSystem`).

### 2.5 Blackwell (sm_120) software notes
The RTX PRO 4500 is a Blackwell GPU with compute capability 12.0. It needs software built for **CUDA 12.8 or newer**: current PyTorch and vLLM releases support it, older wheels and some prebuilt extension packages do not (D-0080, docs/12 R6). Pin the versions in Phase P0 and record them in `versions.md`.
- **CUDA / PyTorch:** torch 2.14.1+cu130 from the official **`cu130`** index, the version of the CPU pin, installed through the `gpu` dependency group (`uv sync --group gpu`, D-0082); its wheel carries sm_120 kernels and P0.1 passes (E-05-01). PyTorch wheels bundle the CUDA runtime, so the CUDA toolkit (`nvcc`) is needed only to compile extensions. If needed, install it from NVIDIA's **WSL-Ubuntu** repository, which contains no driver.
- **Precision:** bf16 and **FP8 tensor cores** are native. The resident model is Qwen3-VL-8B-Instruct FP8 (D-0086). P0.3 compares a 4-bit (AWQ or GPTQ) and an FP8 checkpoint of the same model and keeps the one with better scoring quality on the need set, then lower memory and latency (D-0080). Attention kernels come with vLLM; a separately installed FlashAttention build must include sm_120, otherwise use PyTorch's built-in attention.
- **COLMAP 4.x:** `pycolmap` 4.2+ wheels include **incremental and global mapping and pose-prior bundle adjustment**; both mappers were verified on CPU in `feasibility-lab/`. Build COLMAP from source with `-DCMAKE_CUDA_ARCHITECTURES=120` only for GPU-accelerated steps (e.g., MVS). The standalone GLOMAP repository is archived because it was merged into COLMAP.
- **vLLM:** install it in its **own virtual environment** (it pins its own PyTorch). Check the flags against `vllm serve --help` of the installed version.
- **Repos with custom CUDA ops** (some DUSt3R/MASt3R RoPE kernels, Grounding-DINO ops, older detectors) compile for architecture 120 with CUDA toolkit 12.8 or newer. The design still prefers **pure-PyTorch** components (LightGlue, ALIKED, DINOv2-based VPR, SAM 2, HF detectors) to keep installs simple.

Check: `python -c "import torch; print(torch.cuda.get_device_capability())"` must print `(12, 0)`, and a small bf16 matmul must run.

### 2.6 Disk budget and storage tiers
Estimates for the server's working set:

| Item | Size |
|---|---|
| Ubuntu base + build tools (+ optional CUDA toolkit) | ~5-10 GB |
| Python environments (main stack, vLLM, feasibility-lab) | ~20 GB |
| Models (VLM in two quantizations for P0.3, a same-size text model for the D-0016 check, MegaLoc/DINOv2, ALIKED, LightGlue, OWLv2/Florence-2, SAM 2, SigLIP-2, depth model, docTR, bge-m3) | ~25-35 GB |
| One building scan pass: raw sessions | ~30-60 GB |
| One building scan pass: features, matches, reconstruction, maps | ~25-45 GB |
| Public benchmark subsets (InLoc; LaMAR multi-floor CAB scene), download only what P1.4 needs | tens of GB each |

- **To start Phase P0:** ~60 GB is enough.
- **The WSL disk is capped at 300 GB** (D-0077). With one raw scan pass and two map versions the working set stays near 200 to 250 GB. Raise the cap with `wsl --manage Ubuntu-24.04 --resize <size>` when needed; shrinking it is hard, so it grows only when needed.
- **Storage tiers:**
  1. *Server, hot (C:, inside WSL):* sessions being processed, the current and previous map versions, models, environments.
  2. *Server, backup (D: hard disk):* copies of raw sessions and older map versions, written with `rsync` to `/mnt/d`. Never a working location.
  3. *Laptop-side 4 TB external HDD (archive):* every raw session, kept until the paper's dataset release. Raw sessions are deleted from the server after a map version is built and checked.
- **Transfer:** phone → laptop by USB → server over the network path of §5 when on campus, or by USB drive copied in through Windows. Measure the upload rate in P0.4. At 50 Mbps, 60 GB takes about 3 hours.

### 2.7 Software stack on the server (inside WSL2)

| Area | Packages |
|---|---|
| Env | `uv`, Python 3.12, `tmux`, Docker (optional, inside WSL) |
| API | FastAPI, Uvicorn, Pydantic v2, orjson, python-multipart |
| Vision | PyTorch, torchvision, kornia, `hloc` (cvg/Hierarchical-Localization), `lightglue` (cvg/LightGlue), ALIKED, MegaLoc (torch.hub), PoseLib, pycolmap / COLMAP 4.x, OpenCV, Open3D |
| Semantics | HF Transformers OWLv2 / Florence-2 (Apache-2.0 / MIT), SAM 2, open_clip / SigLIP-2, Depth-Anything-V2 / MoGe-class, **docTR** OCR (Apache-2.0, verified) or PaddleOCR. *Ultralytics YOLOE/YOLO-World are AGPL-3.0, so research use only* |
| Language | vLLM serving **one open VLM** (Qwen-VL class, 7-8B, 4-bit or FP8) for both language and vision roles (D-0016); sentence-transformers (bge-m3 class) |
| Graph/maths | numpy, scipy, networkx, scikit-image, `sknw`, shapely |
| Data/ops | pyarrow/pandas, h5py, SQLite, Rerun.io (3D debugging), Claude Code (inside WSL, D-0078) |

Exact model choices are settled by the benchmarks in Phases P0.3 and P2-P7 (docs/10). The candidates and the evidence for them are in `research-papers/*/FINDINGS.md`.

### 2.8 College agreement and uptime
The workstation belongs to the college, and the team uses it until the project ends (D-0077). Agreed with the team on 2026-10-12:
1. **Admin rights:** the team has them (WSL2, the firewall rule, power settings, the keep-alive task).
2. **Disk:** up to 300 GB on C: for the WSL disk, and D: for backups (§2.6).
3. **Use:** only the team signs in to the machine's Windows account.
4. **Uptime:** always on; it stops only during power cuts.

Still to check: whether the PC powers on by itself when power returns (a BIOS setting).

After any reboot or power cut, someone signs in once through Chrome Remote Desktop so the keep-alive task starts WSL (§2.4).

---

## 3. Phone

### 3.1 Galaxy A56: what matters
- **ARCore:** supported, **Depth API supported** (Google ARCore supported-devices list).
- **Barometer:** **absent** (carrier spec sheets list accelerometer, gyro, compass only). The design therefore detects floors from scene text (room numbers), opportunistic Wi-Fi, motion events (stairs from ARCore height change, lift-ride signatures) and active prompts, never from pressure. This is a feature for publication: many mid-range phones sold in India lack barometers, so the method generalizes.
- **Camera stream for vision:** ARCore's CPU image is **640×480 by default**. A higher-resolution additional stream may be possible at extra cost. Phase P1 measures what the A56 offers (docs/06 §7).
- **Wi-Fi:** scan throttling (≤ 4 scans per 2 min in the foreground) applies to normal users. Disable it via Developer Options **only on the scanning phone**.
- **Storage:** a 1-hour scan at 5 fps JPEG is about 10-15 GB. Keep ≥ 40 GB free before a scan day.
- **Thermal and battery:** continuous AR plus camera plus network is heavy. Carry a 20,000 mAh power bank during scans and studies, and avoid direct sunlight.

### 3.2 Second phone (required for study days)
- **Required for user-study days.** One phone is a single point of failure, and back-to-back sessions hit thermal and battery limits (docs/17 H4-H5). Borrow at least one ARCore-supported phone, ideally another Galaxy A56 or a teammate's ARCore-certified phone. Calibrate per device: Wi-Fi RSSI offset, OCR legibility check, effort model.
- **Optional research uses** of a *different-brand* phone (e.g., a used Pixel 7a/8a, which has a barometer):
  1. cross-device generalization (map from the A56, queries from another phone);
  2. a barometer ablation.

---

## 4. Dev laptop
- **Current state (checked 2026-10-11):** Android Studio 2026.2.1 is installed in `~/.local/opt/android-studio`; the Android SDK and `adb` are installed by its first-run wizard. The system Java is **JDK 27 early-access**, and `~/.zshrc` exports it as `JAVA_HOME`. Builds use the **JDK bundled with Android Studio (JBR 25.0.3)**, set for Gradle at user level (D-0033), never the system JDK.
- **Use it for:** Android Studio (deploy to the physical A56 over USB; ARCore does not run well in the emulator), editing code, Chrome Remote Desktop to the server, the web verification tool, and staging scan sessions to the server and the archive HDD (§2.6).
- **12 GB RAM** is tight for Android Studio + Gradle + Chrome. **Upgrade to 32 GB** if possible; the 7735HS platform uses DDR5 SO-DIMMs. Otherwise, close the emulator and use the physical phone.
- **Radeon 680M:** not useful for this ML stack (ROCm support for this iGPU is unofficial). Do all GPU work on the server.

---

## 5. Network
- **Need:** the phone reaches the server over HTTPS from every floor of the PJ block, with p50 round trip ≤ 80 ms (docs/17 T5).
- **The college network filters traffic.** On 2026-10-12 it dropped connections to Tailscale's control server and to `raw.githubusercontent.com` by server name. The team does not work around the filter.
- **Path (D-0081): the direct campus network.** A phone on campus Wi-Fi (BMS_Students, addresses in 10.100.0.0/16) calls the server's campus address, `https://10.127.10.230:8443`. The college routes the student Wi-Fi to the lab network (10.127.0.0/16), and no third party sits on the path.
- In WSL, mirrored networking lets the API bound in WSL answer on the Windows address. The Hyper-V firewall blocks inbound traffic by default; one rule, `BeliefNav-8443`, opens port 8443 to 10.100.0.0/16 only (§2.4, setup skill F6).
- The API runs behind TLS (Uvicorn) with a self-signed certificate pinned in the app, and every route but `/healthz` needs a per-device key (D-0088, D-0089).
- **Measured in P0.4** from the 5th floor of the PJ block on 2026-10-14 (E-05-09): connection round trip 3.3 ms median from the laptop and about 9 ms from the A56 (Wi-Fi, mobile data off); laptop to server upload about 9 MB/s. The T5 map of stairwells, lift lobbies and other floors is recorded with `tools/t5-logger.sh`.
- **Off the campus Wi-Fi (D-0227): the quick tunnel.** The user unit `bn-quicktunnel` (`server/deploy/systemd/`) runs a Cloudflare quick tunnel from WSL to the campus address, with the origin's certificate checked against the project's own. The app falls back to it when the campus address does not answer, and learns its address from `tunnel_url` in `/healthz`, which the API reads from cloudflared's metrics port (`127.0.0.1:20241`). The address changes whenever the unit restarts. Cloudflare decrypts the traffic at its edge (`PRIVACY.md`). Over mobile data a fix took p50 784 ms, p95 1,071 ms (E-14-01). Map Studio is refused through the tunnel.
- **Limits.** The server's campus address is static (DHCP off, checked 2026-10-14). Cloudflare gives quick tunnels no uptime promise; a private tunnel (Cloudflare Zero Trust, D-0081 option 3b, which needs a payment card) would keep the traffic end-to-end encrypted.

---

## 6. Evaluation and study kit

| Item | Purpose | Approx. cost (INR) |
|---|---|---|
| 20-30 AprilTags (tag36h11, 16-20 cm), printed and mounted on foam board | Ground-truth checkpoints for AR registration error (removed after the study) | 500-1,000 |
| **Total station (borrow from BMSCE Civil Engineering department)** | Survey-grade control points (±5 mm) for independent ground truth (docs/09 §2.2) | free (borrowed) |
| Laser distance meter (40 m) + 30 m tape | Scale checks, tag placement | 2,000-3,500 |
| 20,000 mAh power bank | Long scans and studies | 1,500-2,500 |
| 4 TB external HDD | Raw-scan archive (§2.6) | 8,000-11,000 |
| Clipboard forms, consent sheets, stopwatch app | User study | n/a |
| Participant thank-you (e.g., ₹200 × 24) | User study | ~5,000 |
| Optional used second phone | §3.2 | 20,000-30,000 |

---

## 7. If the server is unavailable for some period
- **Short-term:** rent a 24-48 GB GPU on demand (RunPod / vast.ai / Lightning AI; check current prices) for the mapping jobs. Serving needs a reachable box, so rent it for user-study days only.
- **Free tiers** (Kaggle/Colab T4) are enough for small offline experiments (e.g., conformal calibration, scoring prompts on cached data). They are **not** enough for building-scale SfM or live serving.
- **Everything is packaged** (uv lock, `versions.md`, the setup skill), so moving to another Linux or WSL2 machine takes about an hour plus data transfer.
