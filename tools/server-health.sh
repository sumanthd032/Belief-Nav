#!/usr/bin/env bash
# Read-only health check of the BeliefNav GPU server (S5.7, D-0088).
# Prints one PASS, WARN or FAIL line per check and changes nothing.
#
# Usage: tools/server-health.sh
# Exit status: 0 when nothing failed, 1 otherwise.
#
# Thresholds can be changed with environment variables:
#   BN_MIN_WSL_FREE_GB (default 30)  BN_MIN_WIN_FREE_GB (default 350)
#   BN_MIN_CERT_DAYS   (default 60)  BN_MAX_GPU_TEMP_C  (default 85)
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
data="${BELIEFNAV_DATA:-$HOME/bn-data}"
tls="$HOME/.config/beliefnav/tls"
api="https://127.0.0.1:8443"
vllm="http://127.0.0.1:8001"
min_wsl_free_gb="${BN_MIN_WSL_FREE_GB:-30}"
min_win_free_gb="${BN_MIN_WIN_FREE_GB:-350}"
min_cert_days="${BN_MIN_CERT_DAYS:-60}"
max_gpu_temp_c="${BN_MAX_GPU_TEMP_C:-85}"
# The pin the app carries (D-0088).
pinned_spki="sha256/biLf1SgH2N1Vd4ZfZ2lWrDMo3DTy5sDz7oP8DmwVwHM="
# The only inbound rule for 8443: campus Wi-Fi (BMS_Students) to the API (D-0081).
inbound_rule="BeliefNav-8443"
inbound_scope="10.100.0.0/16"
services=(beliefnav-vllm beliefnav-api)

fails=0
warns=0
pass() { printf 'PASS  %-12s %s\n' "$1" "$2"; }
warn() { printf 'WARN  %-12s %s\n' "$1" "$2"; warns=$((warns + 1)); }
fail() { printf 'FAIL  %-12s %s\n' "$1" "$2"; fails=$((fails + 1)); }
ps_win() { powershell.exe -NoProfile -Command "$1" 2>/dev/null | tr -d '\r\0'; }

echo "== BeliefNav server health ($(date -u '+%Y-%m-%d %H:%M UTC')) =="

# GPU
if command -v nvidia-smi >/dev/null 2>&1; then
  IFS=',' read -r name cap used total temp driver < <(nvidia-smi \
    --query-gpu=name,compute_cap,memory.used,memory.total,temperature.gpu,driver_version \
    --format=csv,noheader,nounits | head -1 | sed 's/, /,/g')
  if [ "$cap" = "12.0" ]; then
    pass gpu "$name, capability $cap, driver $driver, $used/$total MiB"
  else
    fail gpu "$name reports capability $cap, expected 12.0"
  fi
  if [ "$temp" -gt "$max_gpu_temp_c" ]; then warn gpu-temp "${temp} C"; else pass gpu-temp "${temp} C"; fi
else
  fail gpu "nvidia-smi not found (it comes from the Windows driver, /usr/lib/wsl/lib)"
fi

# Disks
wsl_free=$(df -BG --output=avail / | tail -1 | tr -dc '0-9')
if [ "$wsl_free" -lt "$min_wsl_free_gb" ]; then
  warn disk-wsl "$wsl_free GB free on the WSL disk"
else
  pass disk-wsl "$wsl_free GB free on the WSL disk (cap 300 GB)"
fi
win_free=$(ps_win '[int]((Get-PSDrive C).Free / 1GB)')
if [ -z "$win_free" ]; then
  warn disk-win "could not read C: from Windows"
elif [ "$win_free" -lt "$min_win_free_gb" ]; then
  warn disk-win "$win_free GiB free on C:, below the WSL cap plus margin"
else
  pass disk-win "$win_free GiB free on C:"
fi
[ -d "$data" ] && pass data "$(du -sh "$data" 2>/dev/null | cut -f1) in $data"

# Services, linger, keep-alive
for s in "${services[@]}"; do
  state=$(systemctl --user is-active "$s" 2>/dev/null)
  restarts=$(systemctl --user show -p NRestarts --value "$s" 2>/dev/null)
  if [ "$state" = "active" ]; then
    pass "$s" "active, $restarts restarts"
  else
    fail "$s" "$state (journalctl --user -u $s -n 50)"
  fi
done
if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" = "yes" ]; then
  pass linger "on"
else
  fail linger "off: sudo loginctl enable-linger $USER"
fi
task_state=$(ps_win '(Get-ScheduledTask -TaskName "BeliefNav WSL keep-alive" -ErrorAction SilentlyContinue).State')
loops=$(pgrep -x sleep -a | grep -c 'sleep infinity')
if [ "$loops" -eq 1 ]; then
  pass keep-alive "Windows task ${task_state:-unknown}, sleep infinity running"
elif [ "$loops" -gt 1 ]; then
  warn keep-alive "$loops keep-alive loops (expected 1): rerun server/deploy/windows/keepalive-task.ps1 as administrator"
else
  fail keep-alive "no sleep infinity in WSL (Windows task: ${task_state:-missing})"
fi

# API and model
if [ -r "$tls/server.crt" ]; then
  health=$(curl -s -m 10 --cacert "$tls/server.crt" "$api/healthz")
  if [ -n "$health" ] && python3 -c 'import json,sys; d=json.loads(sys.argv[1]); assert d["status"]=="OK"' "$health" 2>/dev/null; then
    pass api "$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); print("OK, maps", d["map_versions"], "| model", d["model_hashes"].get("need_model"))' "$health")"
  else
    fail api "no OK from $api/healthz"
  fi
else
  fail api "no certificate at $tls/server.crt"
fi

# The internet route for phones off the campus Wi-Fi (D-0227)
tunnel_url=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("tunnel_url") or "")' "${health:-}" 2>/dev/null)
if [ -n "$tunnel_url" ]; then
  code=$(curl -s -o /dev/null -m 15 -w '%{http_code}' "$tunnel_url/healthz")
  if [ "$code" = "200" ]; then
    pass tunnel "$tunnel_url answers /healthz"
  else
    warn tunnel "$tunnel_url gave HTTP $code: phones off the campus Wi-Fi cannot reach the API"
  fi
else
  warn tunnel "no tunnel address in /healthz (bn-quicktunnel $(systemctl --user is-active bn-quicktunnel 2>/dev/null)): phones off the campus Wi-Fi cannot reach the API"
fi

# Localization: every current map version loaded with fitted calibrators
if [ -n "${health:-}" ]; then
  loc=$(python3 - "$health" <<'PY' 2>/dev/null
import json, sys
entries = json.loads(sys.argv[1]).get("localization", [])
cur = [e for e in entries if e["current"]]
bad = [e["map_version"] for e in cur if not e["calibrated"]]
cold = [e["map_version"] for e in cur if not e["loaded"]]
stale = [e["map_version"] for e in entries if e["loaded"] and not e["current"]]
desc = "; ".join(
    f"{e['map_version']} {e['p_correct_version']} k={e['cov_inflation']:.0f}"
    + (f" (from {e['calibrators_from']})" if e.get("calibrators_from") else "")
    for e in cur
)
if not cur:
    print("FAIL no current map version is known to localization")
elif bad:
    print("FAIL no calibrators for " + ", ".join(bad) + " (requests get 503)")
elif cold or stale:
    print("WARN " + desc + (" | not loaded: " + ", ".join(cold) if cold else "")
          + (" | stale loaded: " + ", ".join(stale) if stale else ""))
else:
    print("PASS " + desc)
PY
)
  case "$loc" in
    PASS*) pass localization "${loc#PASS }" ;;
    WARN*) warn localization "${loc#WARN }" ;;
    FAIL*) fail localization "${loc#FAIL }" ;;
    *) fail localization "no localization section in /healthz" ;;
  esac
fi
served=$(curl -s -m 5 "$vllm/v1/models" | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"][0]["root"])' 2>/dev/null)
if [ -n "$served" ]; then pass vllm "serving $served"; else fail vllm "no answer from $vllm/v1/models"; fi

# Certificate
if [ -r "$tls/server.crt" ]; then
  end=$(openssl x509 -in "$tls/server.crt" -noout -enddate | cut -d= -f2)
  days=$(( ($(date -d "$end" +%s) - $(date +%s)) / 86400 ))
  spki="sha256/$(openssl x509 -in "$tls/server.crt" -pubkey -noout | openssl pkey -pubin -outform der | openssl dgst -sha256 -binary | base64)"
  key_mode=$(stat -c %a "$tls/server.key" 2>/dev/null)
  if [ "$spki" != "$pinned_spki" ]; then
    fail cert "public key $spki differs from the app pin $pinned_spki"
  elif [ "$days" -lt "$min_cert_days" ]; then
    warn cert "expires in $days days ($end)"
  else
    pass cert "matches the app pin, $days days left"
  fi
  if [ "$key_mode" = "600" ]; then pass cert-key "mode 600"; else fail cert-key "mode $key_mode, expected 600"; fi
fi

# Per-device API keys (S5.9): hashed, owner-only, outside git.
keys_file="$HOME/.config/beliefnav/api-keys.json"
if [ -f "$keys_file" ]; then
  keys_mode=$(stat -c %a "$keys_file")
  active=$(python3 -c 'import json,sys; print(sum(1 for k in json.load(open(sys.argv[1]))["keys"] if not k.get("revoked")))' "$keys_file" 2>/dev/null)
  if [ "$keys_mode" != "600" ]; then
    fail api-keys "key file mode $keys_mode, expected 600"
  else
    pass api-keys "${active:-?} active device keys, mode 600"
  fi
else
  warn api-keys "no key file yet: no device can call the API (python -m beliefnav_api.keys issue --device NAME)"
fi
unauth=$(curl -s -o /dev/null -w '%{http_code}' -m 10 --cacert "$tls/server.crt" -H 'Content-Type: application/json' -d '{}' "$api/v1/need")
if [ "$unauth" = "401" ]; then pass api-auth "a request without a key gets 401"; else fail api-auth "a request without a key got $unauth, expected 401"; fi

# Network exposure: vLLM must stay on loopback. Port 8443 is open inbound to
# campus Wi-Fi only, through one Hyper-V rule (D-0081); everything else blocks.
if ss -ltnH 'sport = :8001' | awk '{print $4}' | grep -qv '^127\.0\.0\.1:'; then
  fail vllm-bind "port 8001 listens beyond 127.0.0.1"
else
  pass vllm-bind "loopback only"
fi
# One "name=remote addresses" item per inbound rule that covers 8443, or "none".
rules=$(ps_win '$r = @(Get-NetFirewallHyperVRule -ErrorAction Stop | Where-Object { $_.LocalPorts -contains 8443 -and $_.Direction -eq "Inbound" }); if ($r.Count -eq 0) { "none" } else { ($r | ForEach-Object { "$($_.Name)=$($_.RemoteAddresses -join ",")" }) -join ";" }')
default_in=$(ps_win '(Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -ErrorAction Stop).DefaultInboundAction')
# Windows may print the scope as a prefix length or as a mask.
m=$(( 0xffffffff ^ ((1 << (32 - ${inbound_scope#*/})) - 1) ))
scope_mask="${inbound_scope%/*}/$(( (m >> 24) & 255 )).$(( (m >> 16) & 255 )).$(( (m >> 8) & 255 )).$(( m & 255 ))"
if [ -z "$rules" ] || [ -z "$default_in" ]; then
  warn inbound "could not read the Hyper-V firewall from Windows"
elif [ "$default_in" != "Block" ]; then
  fail inbound "default inbound action is $default_in, expected Block"
elif [ "$rules" = "none" ]; then
  warn inbound "no rule for 8443: phones on campus Wi-Fi cannot reach the API (D-0081, setup skill F6)"
elif [ "$rules" = "$inbound_rule=$inbound_scope" ] || [ "$rules" = "$inbound_rule=$scope_mask" ]; then
  pass inbound "default Block; 8443 open to $inbound_scope only ($inbound_rule)"
else
  warn inbound "unexpected inbound rules for 8443: $rules (expected $inbound_rule=$inbound_scope)"
fi

# Versions and repository
torch_v=$("$repo/server/.venv/bin/python" -c 'import torch; print(torch.__version__, torch.cuda.is_available())' 2>/dev/null)
vllm_v=$("$repo/server/vllm-env/.venv/bin/python" -c 'import importlib.metadata as m; print(m.version("vllm"))' 2>/dev/null)
case "$torch_v" in
  "2.14.1+cu130 True") pass torch "$torch_v" ;;
  *) fail torch "'$torch_v', expected 2.14.1+cu130 with CUDA (uv sync --group gpu)" ;;
esac
if [ "$vllm_v" = "0.31.0" ]; then pass vllm-env "vllm $vllm_v"; else fail vllm-env "vllm '$vllm_v', expected 0.31.0"; fi
dirty=$(git -C "$repo" status --porcelain | wc -l)
ahead=$(git -C "$repo" rev-list --count '@{u}..HEAD' 2>/dev/null || echo "?")
if [ "$dirty" -eq 0 ] && [ "$ahead" = "0" ]; then
  pass repo "clean, pushed ($(git -C "$repo" log -1 --format=%h))"
else
  warn repo "$dirty changed files, $ahead commits not pushed"
fi

echo "== $fails failed, $warns warnings =="
[ "$fails" -eq 0 ]
