# 11: What System You Need (Hardware, Software, Network, Accessories)

This answers "what kind of system is needed to do this project". It is tailored to what the team has:
- a **Samsung Galaxy A56 5G**;
- a **remote GPU workstation** (NVIDIA **RTX A5000 24 GB**, Windows 11 Pro), reached only over the network;
- a dev laptop with a **Ryzen 7 7735HS + Radeon 680M iGPU + 12 GB RAM**.

Step 5 of `STEPS.md` turns the setup of the chosen GPU machine into a Claude Code skill (`.claude/skills/setup-server/`). The minimum and preferred specifications for that machine are in `SERVER_REQUIREMENTS.md`. This document gives the requirements and the reasons behind them.

---

## 1. Summary

| Role | What | Status |
|---|---|---|
| **GPU server ("edge")** | Remote workstation: **RTX A5000 24 GB** (Ampere), Xeon W-2295 (18 cores / 36 threads), **128 GB RAM**, Windows 11 Pro 23H2. The server stack runs in **Ubuntu 24.04 on WSL2** (D-0015) | Arranged. Accessed over the network only. Needs **≥ 300 GB free disk** before the first building scan (§2.6) |
| **Phone (user + scanner)** | Samsung Galaxy A56 5G: ARCore yes, Depth API yes, **barometer no**, Android 15+ | Have it. The design does **not** need a barometer |
| **Dev laptop** | Coding, Android Studio (the phone connects here by USB), docs, SSH into the server | Have it. RAM upgrade to 32 GB recommended (§4) |
| **Network** | Campus Wi-Fi or mobile data + **Tailscale** overlay joining phone, laptop and server | Free |
| **Raw-scan archive** | 4 TB external HDD on the laptop side (§2.6) | To buy |
| **Evaluation kit** | ~20 AprilTags printed on stiff board, laser distance meter, measuring tape, power bank | ~₹4-6k |
| **Optional** | One more ARCore phone of another brand (ideally with a barometer, e.g., a used Pixel) for cross-device generalization and a with/without-barometer ablation | Nice to have |

No paid LLM API is needed: all language and vision models run locally on the RTX A5000.

---

## 2. GPU server

### 2.1 The machine

| Part | Workstation | Project requirement | Verdict |
|---|---|---|---|
| GPU | RTX A5000, 24 GB GDDR6, Ampere (compute capability **8.6**) | ≥ 16 GB VRAM, Ampere or newer | Fits all online models with one shared VLM (§2.3, D-0016) |
| CPU | Xeon W-2295, 18 cores / 36 threads, 3.0 GHz | 8-16 cores | Good for COLMAP bundle adjustment and feature caching |
| RAM | 128 GB | 64 GB (32 GB minimum) | Give 96 GB to WSL2 (§2.4) |
| Disk | 1.40 TB total, **~160 GB free** | ~300 GB free to scan and map; ~500 GB comfortable | Caution: Free space or add a drive before Phase P1 (§2.6) |
| OS | Windows 11 Pro 23H2 | Linux toolchain | via WSL2 + Ubuntu 24.04 (D-0015) |
| Access | Remote desktop only; the team has no physical access | Always-on, reachable by phone and laptop | Caution: Needs the owner's agreement (§2.8) and the network test in P0.4 (§5) |

### 2.2 How the three machines work together
The phone never connects to the workstation by cable.

| Link | How | Used for |
|---|---|---|
| Phone ⇄ laptop | USB cable or wireless `adb` | Android Studio: install, debug, profile the app; copy scan sessions off the phone |
| Phone ⇄ server | HTTPS over Tailscale (campus Wi-Fi or 5G) | Online queries: relocalization, need search, verification (≤ 1 query/s, ~40-60 KB each; docs/17 §3) |
| Laptop ⇄ server | SSH / VS Code Remote-SSH into WSL over Tailscale; `rsync` for data | Code, mapping jobs, model serving, uploading scan sessions |
| Team ⇄ server desktop | Remote desktop | Windows-side setup only (§2.4) |

Android Studio stays on the laptop: it must see the phone over USB, and a remote desktop cannot.

### 2.3 GPU memory budget (24 GB)
One open **vision-language model serves both the language role** (need expansion, yes/no need scoring with log-probs) **and the vision role** (verification, captions) (D-0016). With a 4-bit checkpoint, all online models stay resident at once. These figures are estimates and are measured in Phase P0:

| Resident model / data | Approx. VRAM |
|---|---|
| Windows desktop + remote-desktop session | ~0.5-1 GB |
| CUDA contexts (API process + vLLM process) | ~0.5-1 GB |
| Global VPR model (DINOv2-B class, fp16) + activations | ~1-2 GB |
| ALIKED + LightGlue (batch of 8 pairs) | ~1-2 GB |
| Global descriptor DB (12k keyframes, fp16) | ~0.2 GB |
| VLM 7-8B (4-bit AWQ/GPTQ) weights, including the vision encoder | ~6-7 GB |
| vLLM KV cache + image activations (capped with `--gpu-memory-utilization`) | ~3-5 GB |
| **Total online** | **~12-18 GB of 24 GB** |

- **Cap vLLM explicitly.** By default vLLM reserves 90% of GPU memory. Start it with `--gpu-memory-utilization ≈ 0.45` (≈ 11 GB) and tune it in P0.3.
- **Mapping runs** (SfM, scene graph) stop the online services, or run at night. The caption stage of mapping uses the same vLLM server while the other jobs are stopped.
- **Speed.** The P3.1 target (p50 ≤ 150 ms server-side per fix) is kept. If it is missed, reduce the matched candidates per query (8 → 5) or the keypoints (2,048 → 1,024) and record the trade-off.

### 2.4 Platform: Windows 11 + WSL2
All project software runs inside **Ubuntu 24.04 on WSL2**. Windows only supplies the GPU driver, networking, Tailscale and uptime settings (D-0015).

| Setting | Value | Why |
|---|---|---|
| NVIDIA driver | Install the **Windows** RTX production driver, recent enough for the CUDA version of the PyTorch wheels (R570+ for `cu128`; R580+ for `cu130`). **Never install an NVIDIA driver inside WSL** | WSL2 uses the Windows driver through `/usr/lib/wsl/lib` |
| Driver model | `nvidia-smi` on Windows must show **WDDM**, not TCC | CUDA in WSL2 needs WDDM |
| `%UserProfile%\.wslconfig` | `memory=96GB`, `processors=32`, `swap=16GB`, `networkingMode=mirrored`, `dnsTunneling=true`, `firewall=true`; `[experimental] sparseVhd=true`, `autoMemoryReclaim=gradual` | Leaves 32 GB and 4 threads for Windows. Mirrored networking lets Tailscale on Windows reach services in WSL |
| Distro location | The WSL virtual disk (`ext4.vhdx`) lives on the drive with the most free space | The virtual disk grows with data and does not shrink by itself |
| Data location | Repository and data **inside the Linux file system** (`~/beliefnav`, `~/bn-data`), never on `/mnt/c` | Access to Windows drives from WSL is many times slower |
| Inbound ports | Hyper-V firewall rules for SSH (2222) and the API (8443); services bind to the Tailscale address | Mirrored mode blocks inbound traffic by default |
| Keep-alive | A Task Scheduler task at log-on runs `wsl.exe -d Ubuntu-24.04 --exec sleep infinity` | WSL stops a distro when no Windows process holds it |
| Power / updates | Never sleep on AC power; Windows Update active hours set and updates paused around scan and study days; end remote-desktop sessions with **Disconnect**, not Sign out | Services stay up between remote-desktop visits |

**Disk-space check:** inside WSL, `df -h /` shows the virtual disk's maximum size, not the free space on the Windows drive. Check real free space from Windows (`Get-PSDrive -PSProvider FileSystem`).

### 2.5 Ampere (sm_86) software notes
Ampere is supported by every current CUDA, PyTorch and vLLM release. Pin the versions in Phase P0 and record them in `versions.md`.
- **CUDA / PyTorch:** any current CUDA 12.x/13.x wheel works. Use the official **`cu128`** index for consistency with `feasibility-lab/` (*verified 2026-10-02:* `cu128` wheels go up to torch 2.11.0, `cu129` up to 2.13.0, `cu130` up to 2.14.1). PyTorch wheels bundle the CUDA runtime, so the CUDA toolkit (`nvcc`) is needed only to compile extensions. If needed, install it from NVIDIA's **WSL-Ubuntu** repository, which contains no driver.
- **Precision:** bf16 and FlashAttention-2 work. Ampere has **no FP8 tensor cores**, so prefer **AWQ/GPTQ 4-bit or bf16** checkpoints. FP8 checkpoints run only through weight-only kernels; check vLLM's quantization support table for compute capability 8.6 before choosing one.
- **COLMAP 4.x:** `pycolmap` 4.2+ wheels include **incremental and global mapping and pose-prior bundle adjustment**; both mappers were verified on CPU in `feasibility-lab/`. Build COLMAP from source with `-DCMAKE_CUDA_ARCHITECTURES=86` only for GPU-accelerated steps (e.g., MVS). The standalone GLOMAP repository is archived because it was merged into COLMAP.
- **vLLM:** install it in its **own virtual environment** (it pins its own PyTorch). Check the flags against `vllm serve --help` of the installed version.
- **Repos with custom CUDA ops** (some DUSt3R/MASt3R RoPE kernels, Grounding-DINO ops, older detectors) compile for sm_86 with the CUDA toolkit. The design still prefers **pure-PyTorch** components (LightGlue, ALIKED, DINOv2-based VPR, SAM 2, HF detectors) to keep installs simple.

Check: `python -c "import torch; print(torch.cuda.get_device_capability())"` must print `(8, 6)`, and a small bf16 matmul must run.

### 2.6 Disk budget and storage tiers
Estimates for the server's working set:

| Item | Size |
|---|---|
| Ubuntu base + build tools (+ optional CUDA toolkit) | ~5-10 GB |
| Python environments (main stack, vLLM, feasibility-lab) | ~20 GB |
| Models (VLM 4-bit, MegaLoc/DINOv2, ALIKED, LightGlue, OWLv2/Florence-2, SAM 2, SigLIP-2, depth model, docTR, bge-m3) | ~25 GB |
| One building scan pass: raw sessions | ~30-60 GB |
| One building scan pass: features, matches, reconstruction, maps | ~25-45 GB |
| Public benchmark subsets (InLoc; LaMAR multi-floor CAB scene), download only what P1.4 needs | tens of GB each |

- **To start Phase P0:** ~60 GB free is enough.
- **Before the first building scan (P1):** **≥ 300 GB free**, ~500 GB comfortable. Ask the owner to free space or add a drive.
- **Storage tiers:**
  1. *Server (hot):* sessions being processed, the current and previous map versions, models, environments.
  2. *Laptop-side 4 TB external HDD (archive):* every raw session, kept until the paper's dataset release. Raw sessions are deleted from the server after a map version is built and checked.
- **Transfer:** phone → laptop by USB → server with `rsync` over Tailscale. Measure the upload rate in P0.4. At 50 Mbps, 60 GB takes about 3 hours.

### 2.7 Software stack on the server (inside WSL2)

| Area | Packages |
|---|---|
| Env | `uv`, Python 3.12, `tmux`, Docker (optional, inside WSL) |
| API | FastAPI, Uvicorn, Pydantic v2, orjson, python-multipart |
| Vision | PyTorch, torchvision, kornia, `hloc` (cvg/Hierarchical-Localization), `lightglue` (cvg/LightGlue), ALIKED, MegaLoc (torch.hub), PoseLib, pycolmap / COLMAP 4.x, OpenCV, Open3D |
| Semantics | HF Transformers OWLv2 / Florence-2 (Apache-2.0 / MIT), SAM 2, open_clip / SigLIP-2, Depth-Anything-V2 / MoGe-class, **docTR** OCR (Apache-2.0, verified) or PaddleOCR. *Ultralytics YOLOE/YOLO-World are AGPL-3.0, so research use only* |
| Language | vLLM serving **one open VLM** (Qwen-VL class, 7-8B, 4-bit) for both language and vision roles (D-0016); sentence-transformers (bge-m3 class) |
| Graph/maths | numpy, scipy, networkx, scikit-image, `sknw`, shapely |
| Data/ops | pyarrow/pandas, h5py, SQLite, Rerun.io (3D debugging), Tailscale (on Windows) |

Exact model choices are settled by the benchmarks in Phases P0.3 and P2-P7 (docs/10). The candidates and the evidence for them are in `research-papers/*/FINDINGS.md`.

### 2.8 Owner agreement and uptime
The workstation belongs to someone else, so agree on these points with the owner before Phase P0:
1. **Admin rights** for WSL2, Tailscale, the Hyper-V firewall rules, power settings and the keep-alive task.
2. **Disk:** ≥ 300 GB free by Phase P1 (§2.6).
3. **Shared use:** if others use the GPU, agree on reserved windows for scan processing and **exclusive use on user-study days**. Another person's GPU job during a study session causes latency spikes or out-of-memory errors.
4. **Uptime:** always on; reboots for updates are announced and avoided on study days.
5. **Network policy:** Tailscale is allowed on the owner's network.

After any reboot, someone must sign in once through remote desktop so the keep-alive task starts WSL (§2.4).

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
- **Use it for:** Android Studio (deploy to the physical A56 over USB; ARCore does not run well in the emulator), editing code, VS Code Remote-SSH into WSL on the server, the web verification tool, and staging scan sessions to the server and the archive HDD (§2.6).
- **12 GB RAM** is tight for Android Studio + Gradle + Chrome. **Upgrade to 32 GB** if possible; the 7735HS platform uses DDR5 SO-DIMMs. Otherwise, close the emulator and use the physical phone.
- **Radeon 680M:** not useful for this ML stack (ROCm support for this iGPU is unofficial). Do all GPU work on the server.

---

## 5. Network
- **Tailscale** (free personal plan) on the server (Windows, "Run unattended" on), the phone(s) and the laptop. It avoids campus Wi-Fi client isolation and NAT, and encrypts traffic. WSL services are reached through the Windows Tailscale address via mirrored networking (§2.4). If that path fails, Tailscale runs inside WSL instead (the setup skill covers both).
- **Measure early, in P0.4,** not only in P3.6: `tailscale ping <server>` from the laptop on campus Wi-Fi inside the BMSCE block, and an ICMP/HTTP ping from the phone on Wi-Fi and 5G. The connection must be **direct** (not relayed through DERP), with p50 RTT ≤ 80 ms (docs/17 T5). If it is relayed, ask the network admin on the server's side to allow Tailscale's UDP traffic (default port 41641), then measure again.
- The server's FastAPI binds to the Tailscale address only, behind TLS (Caddy or Uvicorn TLS).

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
