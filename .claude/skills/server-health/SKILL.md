---
name: server-health
description: Read-only health check of the BeliefNav GPU server (the college RTX PRO 4500 Blackwell workstation, Ubuntu 24.04 in WSL2): GPU, disks, services, API, model, versions, certificate, network exposure and the WSL keep-alive. Use when asked whether the server is healthy, after a reboot or power cut, before heavy work on the server, or on /server-health. It changes nothing.
---

# Server health (read-only)

This skill only reads. It never starts, stops or restarts a service, changes a file, a firewall rule or a scheduled task, or deletes anything. If a check fails, explain the fix and ask the team before doing it.

1. Run both checks inside WSL on the server:
```bash
~/beliefnav/tools/server-health.sh
~/beliefnav/tools/sysmon.sh
```
2. Report every FAIL and WARN line in plain words, with its likely cause and the fix below. Report the PASS lines as one short summary.
3. If the team asks for a fix, it is a separate action that needs their approval, outside this skill.

| Check | What it means when it fails | Fix (after approval) |
|---|---|---|
| gpu | `nvidia-smi` is missing or the GPU is not compute capability 12.0 | Check the Windows driver (setup skill A1); never install a driver inside WSL |
| gpu-temp | GPU above 85 C | Look for a runaway job (`nvidia-smi`); check the room and the fans |
| disk-wsl, disk-win | Little space on the WSL disk (300 GB cap) or on C: | Look at `du -sh ~/bn-data/*`; old experiment outputs and unused checkpoints go first; never delete data without asking |
| beliefnav-vllm, beliefnav-api | A service is not active | `journalctl --user -u NAME -n 100`; restart with `systemctl --user restart NAME` |
| linger | Services stop when nobody is signed in to WSL | `sudo loginctl enable-linger beliefnav` (team) |
| keep-alive | WSL is not held open from Windows | Setup skill F4; check the task in an administrator PowerShell |
| api, vllm | The API or the model does not answer | Service logs as above; vLLM needs about 2 minutes to start, the API a few seconds with the fitted cache |
| cert, cert-key | The certificate does not match the app pin, expires within 60 days, or its key is readable by others | A new certificate means a new app build (D-0088): ask the team |
| vllm-bind | vLLM listens beyond 127.0.0.1 | Check the `--host` flag in `server/deploy/systemd/beliefnav-vllm.service` |
| inbound | The default inbound action is not Block, the `BeliefNav-8443` rule is missing, or 8443 is open beyond campus Wi-Fi (10.100.0.0/16) | Without the rule phones cannot reach the API: the team recreates it (setup skill F6). Any other rule or scope: ask the team before changing it (D-0081) |
| torch, vllm-env | An environment lost its pinned packages | `cd ~/beliefnav/server && uv sync --group gpu`; `cd server/vllm-env && uv sync` |
| repo | Uncommitted changes or unpushed commits | Commit and push the finished work (pushes after each sub-task during Step 5) |

After a reboot or power cut: someone signs in once over Chrome Remote Desktop, the keep-alive task starts WSL, and systemd starts both services. Run this skill about 3 minutes later.
