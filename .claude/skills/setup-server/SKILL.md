---
name: setup-server
description: Set up, rebuild or repair the BeliefNav GPU server, the college RTX PRO 4500 Blackwell workstation with Ubuntu 24.04 in WSL2 (D-0077, D-0080). Part A runs on Windows and part B bootstraps Ubuntu, Claude Code and GitHub (both done by the team over Chrome Remote Desktop); part C installs the GPU stack from inside WSL. Use when asked to set up or rebuild the server, or on /setup-server.
---

# Set up the BeliefNav server

Machine facts are in `docs/11 §2.1`; the settings and their reasons in `docs/11 §2.4` to `§2.6`; pinned versions in `versions.md`.

Rules for every part:
- Never install an NVIDIA driver inside WSL. WSL uses the Windows driver.
- Repository and data live in the Linux file system (`~/beliefnav`, `~/bn-data`), never on `/mnt/c` or `/mnt/d`.
- On Windows, `curl.exe` downloads need `--ssl-no-revoke`: the college network blocks certificate revocation servers, so Windows' revocation check fails.
- The college network filters traffic. Never work around it: no Tailscale, tunnel or proxy. Phones reach the server directly over campus Wi-Fi (D-0081, F6). A file hosted only on a blocked site is downloaded on another network and copied in.
- Every installed version goes into `versions.md`, every new component into `THIRD_PARTY.md`.

## Part A. Windows (team, PowerShell as administrator, over Chrome Remote Desktop)

A1. Check the GPU and disk. `nvidia-smi` must show the RTX PRO 4500, driver 580 or newer, and `WDDM`; C: needs more free space than the 300 GB cap.
```powershell
nvidia-smi
Get-PSDrive C
```

A2. Remove Tailscale if it is still installed: Settings, Apps, Installed apps, Tailscale, Uninstall.

A3. Write the WSL settings (`docs/11 §2.4`) and restart WSL so they apply. Docker Desktop shares these limits.
```powershell
@"
[wsl2]
memory=48GB
processors=20
swap=16GB
networkingMode=mirrored
dnsTunneling=true
firewall=true

[experimental]
sparseVhd=true
autoMemoryReclaim=gradual
"@ | Set-Content -Encoding ascii "$env:USERPROFILE\.wslconfig"
wsl --shutdown
```

A4. Download the official Ubuntu 24.04 WSL image (389 MB) and check it. `wsl --install` cannot be used by name, because it reads its list from `raw.githubusercontent.com`, which the college blocks. The hash must be `BB415D824822C4B878125729AF451A5D18FB13D1CF5CBED9A7393AD64AC6039E` (from `https://releases.ubuntu.com/noble/SHA256SUMS`).
```powershell
New-Item -ItemType Directory -Force C:\WSL | Out-Null
curl.exe --ssl-no-revoke -L -o C:\WSL\ubuntu-24.04.5-wsl-amd64.wsl https://releases.ubuntu.com/noble/ubuntu-24.04.5-wsl-amd64.wsl
(Get-FileHash C:\WSL\ubuntu-24.04.5-wsl-amd64.wsl -Algorithm SHA256).Hash
```

A5. Install it on C: with the 300 GB cap and make it the default. It opens Ubuntu and asks for a new Linux user name and password: use `beliefnav` and a password the team keeps.
```powershell
wsl --install --from-file C:\WSL\ubuntu-24.04.5-wsl-amd64.wsl --name Ubuntu-24.04 --location C:\WSL\Ubuntu-24.04 --vhd-size 300GB
wsl --set-default Ubuntu-24.04
```

A6. Never sleep on mains power. In Settings, Windows Update, Advanced options, set active hours to the working day.
```powershell
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
```

## Part B. Bootstrap inside Ubuntu (team, in the Ubuntu window)

B1. Base packages, and a check that systemd runs (the command must print `systemd`).
```bash
sudo apt update && sudo apt -y upgrade
sudo apt -y install git curl ca-certificates build-essential tmux unzip gh
ps -p 1 -o comm=
```

B2. Git identity, the same as on the laptop (D-0078), and one stored credential per repository (D-0079).
```bash
git config --global user.name "Sumanth D"
git config --global user.email "sumanthd032@gmail.com"
git config --global init.defaultBranch main
git config --global credential.helper store
git config --global credential.https://github.com.useHttpPath true
```

B3. Two fine-grained GitHub tokens (D-0079), made on github.com under Settings, Developer settings, Personal access tokens, Fine-grained tokens, Generate new token. A fine-grained token gives the same permissions to all its repositories, so read and write for one and read only for the other needs two tokens.
- Token 1, `beliefnav-server`: expiry 90 days; Only select repositories: `Belief-Nav`; permissions Contents read and write, Actions read only (Metadata read only is added by GitHub).
- Token 2, `beliefnav-research-read`: expiry 90 days; Only select repositories: `BeliefNav-research`; permission Contents read only.

B4. Clone both. When git asks, the user name is `sumanthd032` and the password is the token (token 1 for the first clone, token 2 for the second). Git stores them in `~/.git-credentials`, readable only by this user.
```bash
git clone https://github.com/sumanthd032/Belief-Nav.git ~/beliefnav
git clone https://github.com/sumanthd032/BeliefNav-research.git ~/beliefnav-research
chmod 600 ~/.git-credentials
cd ~/beliefnav && tools/install-hooks.sh && git config core.hooksPath
```

B5. GitHub CLI for CI checks, with token 1: choose GitHub.com, HTTPS, "Paste an authentication token". If it asks to set up git with GitHub credentials, answer No (git already has its own per-repository tokens).
```bash
gh auth login
```

B6. Claude Code (D-0078). If the installer fails, send its error to the team's laptop session.
```bash
curl -fsSL https://claude.ai/install.sh | bash
cd ~/beliefnav && claude
```
Sign in when asked (open the printed link in Chrome on the server), then say: **"Read HANDOFF.md and continue."** From here Claude on the server runs part C.

## Part C. GPU stack inside WSL (Claude on the server)

Run `tools/sysmon.sh` before heavy steps. Commit after each finished piece.

C1. Driver and disk. `nvidia-smi` inside WSL must list the GPU (it comes from `/usr/lib/wsl/lib`). Real free space comes from Windows: `powershell.exe -NoProfile -Command "Get-PSDrive C"`.

C2. uv at the pinned version, then Python 3.12 for the workspace.
```bash
curl -LsSf https://astral.sh/uv/0.12.21/install.sh | sh
cd ~/beliefnav/server && uv python install && uv sync
```

C3. Data folders and model cache (`ARCHITECTURE.md §12.5`), set in `~/.profile`:
```bash
mkdir -p ~/bn-data/{sessions,maps,datasets,models,hf_cache,experiments,logs}
cat >> ~/.profile <<'EOF'
export BELIEFNAV_DATA="$HOME/bn-data"
export HF_HOME="$BELIEFNAV_DATA/hf_cache"
EOF
```

C4. PyTorch 2.14.1 for Blackwell from the `cu130` index, through the `gpu` dependency group (D-0082). It conflicts with the CPU `llm` group, so CI and the laptop are unaffected. A plain `uv sync` is exact and removes the CUDA torch: on the server always sync with the group.
```bash
cd ~/beliefnav/server && uv sync --group gpu
```

C5. P0.1 acceptance (`docs/10`, E-05-01): capability `(12, 0)`, a bf16 matmul benchmark, the free space on C: from Windows against the 300 GB cap. It writes `$BELIEFNAV_DATA/experiments/E-05-01/` and `server/eval/reports/step05_gpu.md`, and must end with `pass: True`. Record versions in `versions.md`.
```bash
cd ~/beliefnav/server && uv run --group gpu python -m beliefnav_eval.gpu_check
```

## Part D. Vision stack (Claude on the server, S5.3)

D1. Environment file for uv. Claude's shell does not read `~/.profile`, so uv commands load the data paths with `--env-file` (the project's permission rule matches commands that start with `~/.local/bin/uv`). The same four variables are exported in `~/.profile` for interactive shells.
```bash
mkdir -p ~/.config/beliefnav
printf '%s\n' BELIEFNAV_DATA=$HOME/bn-data HF_HOME=$HOME/bn-data/hf_cache TORCH_HOME=$HOME/bn-data/models/torch DOCTR_CACHE_DIR=$HOME/bn-data/models/doctr > ~/.config/beliefnav/server.env
```

D2. The vision stack is part of the `gpu` group (D-0083), so C4 already installed it. Data for the check, outside the repository: `~/bn-data/datasets/sacre_coeur` (the `datasets/sacre_coeur` folder of the hloc repository) and `~/bn-data/datasets/feasibility` (the `feasibility-lab/assets` photos of the research archive).

D3. P0.2 acceptance (E-05-02). The first run downloads about 1.6 GB of weights (MegaLoc from Hugging Face; ALIKED, LightGlue and docTR from GitHub releases, docTR's slowly through the college network). Every block must pass.
```bash
cd ~/beliefnav/server && ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_eval.vision_check
```

## Part E. vLLM and the language model (Claude on the server, S5.4)

E1. vLLM in its own environment (D-0084):
```bash
cd ~/beliefnav/server/vllm-env && ~/.local/bin/uv sync
printf '%s\n' VLLM_USE_DEEP_GEMM=0 VLLM_USE_FLASHINFER_SAMPLER=0 > ~/.config/beliefnav/vllm.env
```
Both settings are needed while the server has no CUDA toolkit: DeepGEMM and the FlashInfer sampler compile kernels at start-up.

E2. Checkpoints (revisions in `versions.md`). On the college network use one plain stream: `HF_HUB_DISABLE_XET=1` is in `server.env`, and `--max-workers 1` keeps one connection (about 11 MB/s; the parallel downloader drops to 0.2 MB/s).
```bash
cd ~/beliefnav/server/vllm-env
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env hf download Qwen/Qwen3-VL-8B-Instruct-FP8 --revision 9cdc6310a8cb770ce18efaf4e9935334512aee45 --max-workers 1
```

E3. P0.3 acceptance (E-05-03): starts vLLM for each checkpoint in turn (needs the AWQ and text checkpoints of D-0084 as well), about 15 minutes.
```bash
cd ~/beliefnav/server && ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_eval.step5_vlm
```

## Part F. API online (S5.5)

F1. Certificate (Claude, once for the project; the app pins its public key, so a new one means a new app build):
```bash
mkdir -p ~/.config/beliefnav/tls && chmod 700 ~/.config/beliefnav/tls && cd ~/.config/beliefnav/tls
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1095 -subj "/CN=beliefnav-server" -addext "subjectAltName=IP:10.127.10.230,IP:127.0.0.1,DNS:localhost" -keyout server.key -out server.crt
chmod 600 server.key
```
The current pin is `sha256/biLf1SgH2N1Vd4ZfZ2lWrDMo3DTy5sDz7oP8DmwVwHM=` (D-0088).

F2. Services (Claude): `~/beliefnav/server/deploy/install-services.sh` links and starts `beliefnav-vllm` and `beliefnav-api`. Logs: `journalctl --user -u beliefnav-api -u beliefnav-vllm -f`. The first start of the API fits the need pipeline on the model for several minutes and caches the result.

F3. Linger (team, in Ubuntu), so the services run without anyone signed in to WSL:
```bash
sudo loginctl enable-linger beliefnav
loginctl show-user beliefnav -p Linger
```

F4. Keep-alive task (team, PowerShell as administrator). WSL stops the distribution when no Windows process holds it; this task holds it from a hidden PowerShell loop (`wsl.exe -d Ubuntu-24.04 --exec sleep infinity`, restarted 10 s after it ends). `server/deploy/windows/keepalive-task.ps1` registers it: at sign-in and every 5 minutes for ever, one instance only (IgnoreNew), so a killed loop returns within 5 minutes; no time limit; it also stops any extra copies. (`conhost.exe --headless` does not work here: started on its own it exits without running `wsl.exe`.) A task made in an administrator PowerShell can only be changed from one. Copy the script to the Windows desktop (`cp server/deploy/windows/keepalive-task.ps1 /mnt/c/Users/PC-07/Desktop/`), then in an administrator PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Desktop\keepalive-task.ps1"
```
It must print `Loops: 1`. From Ubuntu, `pgrep -c -x sleep` must print 1, and `tools/server-health.sh` reports `keep-alive` PASS (WARN if there are several loops).
After a reboot or power cut, someone signs in once over Chrome Remote Desktop; the task starts WSL and systemd starts both services.

F5. Per-device API keys (S5.9, D-0089; docs/06 §2.7). Every route but `/healthz` needs `X-API-Key`. Issue one key per device and hand it over privately; it is shown only once and stored only as a hash in `~/.config/beliefnav/api-keys.json` (mode 600). Revoke a lost device's key at once; it stops working at the next request.
```bash
cd ~/beliefnav/server
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_api.keys issue --device galaxy-a56-team
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_api.keys list
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python -m beliefnav_api.keys revoke KEY_ID
```

F6. Inbound rule for the API (team, PowerShell **as administrator**; D-0081). Phones reach the server directly over campus Wi-Fi (BMS_Students, 10.100.0.0/16). The Hyper-V firewall blocks all inbound traffic to WSL by default; this one rule opens 8443 to that range only. A normal PowerShell window fails with "Access is denied".
```powershell
New-NetFirewallHyperVRule -Name BeliefNav-8443 -DisplayName "BeliefNav API 8443" -Direction Inbound -VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -Protocol TCP -LocalPorts 8443 -RemoteAddresses 10.100.0.0/16 -Action Allow
Get-NetFirewallHyperVRule -Name BeliefNav-8443 | Select-Object Name, Action, LocalPorts, RemoteAddresses
```
The GUID is WSL's VM creator ID. To close the API again: `Remove-NetFirewallHyperVRule -Name BeliefNav-8443`.

F6b. GPU clock lock (team, PowerShell **as administrator**; E-10-05, D-0180). Routine queries arrive about 1.5 s apart, and an idle GPU clocks down between them, which costs about 35 to 40 ms per query. `server/deploy/windows/gpu-clocks.ps1` locks the graphics clock to 1800 to 3090 MHz and the memory clock to 14001 MHz now and registers the "BeliefNav GPU clocks" task, which applies it again at every start of Windows. WSL cannot do this (nvidia-smi answers "does not have permission"). Copy it to the Windows desktop (`cp server/deploy/windows/gpu-clocks.ps1 /mnt/c/Users/PC-07/Desktop/`), then in an administrator PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Desktop\gpu-clocks.ps1"
```
It prints the task state and the clocks (at least 1800 MHz graphics and 14001 MHz memory while idle). Undo: `nvidia-smi -rgc`, `nvidia-smi -rmc` and `Unregister-ScheduledTask -TaskName 'BeliefNav GPU clocks'`.

F7. Check (Claude): `curl --cacert ~/.config/beliefnav/tls/server.crt https://127.0.0.1:8443/healthz`, then `tools/server-health.sh`, whose `inbound` line must PASS. From a laptop or phone on campus Wi-Fi, `https://10.127.10.230:8443/healthz` answers (a certificate warning in a browser is expected).
