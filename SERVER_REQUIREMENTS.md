# GPU server requirements

This page says what the BeliefNav server machine needs, and why. It is written so the team can hand it to the college when asking for a machine, and so Step 5 can check a machine before setting it up (D-0026). The reasoning and budgets behind each number are in `docs/11`. The confirmed machine is in section 4 (D-0077).

---

## 1. What the server does
- **Online (during navigation):** image retrieval, feature matching and pose solving for every localization query (target p50 150 ms), need scoring with a local vision-language model (target p50 2.5 s), and arrival checks.
- **Offline (once per building version):** building the 3D map from walking scans, text and object detection, captions, graphs. About one day of unattended GPU time per build.
- **Always reachable** from the phones in the building over the network, during tests and the user study.

## 2. Requirements

| Part | Minimum | Preferred | Why |
|---|---|---|---|
| **GPU** | NVIDIA, **24 GB VRAM**, Ampere (RTX 30xx / A-series) or newer | 32 to 48 GB VRAM (for example RTX A6000, RTX 6000 Ada, L40S, RTX 5090), Ada or newer | All online models stay resident at once: retrieval, matching, a 4-bit 7 to 8B vision-language model and its cache need about 12 to 18 GB; more memory leaves room for larger models and parallel users. NVIDIA is required (CUDA); AMD and Intel GPUs are not supported by the stack |
| **CPU** | 8 cores | 16 cores or more | Map reconstruction (bundle adjustment) is CPU-bound |
| **RAM** | 32 GB | 64 to 128 GB | Mapping a 5-floor block holds large feature and match sets in memory |
| **Free disk** | 300 GB SSD | 1 TB NVMe SSD | Models and environments (about 50 GB), one building scan (30 to 60 GB raw), map products (25 to 45 GB), two map versions, public benchmark subsets |
| **Operating system** | Windows 11 with WSL2 (Ubuntu 24.04) | **Native Ubuntu 24.04 LTS** | The stack is Linux-first; vLLM does not run on native Windows. Native Linux is simpler and faster than WSL2 |
| **Access** | SSH (and remote desktop on Windows) | SSH with keys; physical access for emergencies | The team works remotely; Claude Code runs over SSH |
| **Admin rights** | Enough to install the NVIDIA driver, WSL and user services | Full sudo | Driver updates, firewall rules, services |
| **Network** | Wired; phones in the building reach it over HTTPS, either on the campus network directly or through a VPN or tunnel the college allows | Same building or campus network as the test site | A direct path keeps round trips under 80 ms (`docs/11 §5`) |
| **Uptime** | On during working hours and test days | Always on; reboots announced | The phone app needs the server for every localization |
| **Sharing** | Shared, with reserved windows | Dedicated to BeliefNav | On user-study days the GPU must serve BeliefNav only |

## 3. Questions to ask the machine owner
1. Which GPU, how much VRAM, and is anyone else using it? When?
2. Native Linux possible, or Windows only?
3. How much free disk can the project have, and can a drive be added?
4. Will we get admin (sudo) rights, or who installs the driver and services?
5. Is the machine always on? Who reboots it, and when?
6. Can phones on campus Wi-Fi reach the machine directly? If not, is a VPN or tunnel (Tailscale, Cloudflare Tunnel) allowed on its network?
7. Where is it physically (same campus as the test building)?
8. Can we have exclusive use on user-study days?

## 4. Candidates

| Machine | GPU | RAM | Disk free | OS | Status |
|---|---|---|---|---|---|
| College workstation on the BMSCE campus | RTX PRO 4500 Blackwell 32 GB | 64 GB | C: NVMe SSD, 655 GB free (project cap 300 GB); D: hard disk, 1.79 TB free (backups) | Windows 11 Pro for Workstations, stack in WSL2 | **Confirmed** (D-0077) |
| Remote workstation (owner outside the team) | RTX A5000 24 GB (Ampere) | 128 GB | about 160 GB (needs 300 GB) | Windows 11 Pro, stack in WSL2 (D-0015) | Fallback |

The college workstation meets the preferred level for GPU memory, RAM and disk, and the minimum for CPU cores (12 cores, 24 threads). Its network filters traffic; phones on campus Wi-Fi reach it directly on port 8443 (D-0081).

## 5. If no suitable machine is available
- Rent a 24 to 48 GB cloud GPU for mapping runs and for test and study days (`docs/11 §7`). The setup is scripted, so moving takes about an hour plus data transfer.
- Small offline experiments (calibration, scoring on cached data) run on free notebook GPUs or on the laptop CPU.
