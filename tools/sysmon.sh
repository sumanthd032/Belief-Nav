#!/usr/bin/env bash
# System monitor for Belief-Nav machines (laptop, GPU server, WSL2).
# Prints CPU load, memory, swap, disk, temperature and GPU state, and
# warns when a heavy job (Gradle build, model load, mapping run) is risky.
#
# Usage:
#   tools/sysmon.sh           full report
#   tools/sysmon.sh --brief   one line, for logs and step summaries
#   tools/sysmon.sh --watch 5 refresh every 5 seconds (Ctrl+C to stop)
#
# Thresholds can be changed with environment variables:
#   BN_MIN_AVAIL_MB (default 1500)  BN_MAX_SWAP_PCT (default 50)
#   BN_MIN_DISK_GB  (default 20)    BN_MAX_TEMP_C   (default 90)
#   BN_MAX_GPU_TEMP_C (default 85)
set -uo pipefail

min_avail_mb="${BN_MIN_AVAIL_MB:-1500}"
max_swap_pct="${BN_MAX_SWAP_PCT:-50}"
min_disk_gb="${BN_MIN_DISK_GB:-20}"
max_temp_c="${BN_MAX_TEMP_C:-90}"
max_gpu_temp_c="${BN_MAX_GPU_TEMP_C:-85}"
data_dir="${BELIEFNAV_DATA:-$HOME/bn-data}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

mem_field() { awk -v k="$1" '$1 == k":" {print int($2/1024)}' /proc/meminfo; }

# Hottest CPU sensor in C, or empty when there is none (WSL exposes none).
max_temp() {
  local best="" t
  for z in /sys/class/thermal/thermal_zone*/temp /sys/class/hwmon/hwmon*/temp*_input; do
    [ -r "$z" ] || continue
    t=$(( $(cat "$z" 2>/dev/null || echo 0) / 1000 ))
    { [ -z "$best" ] || [ "$t" -gt "$best" ]; } && best="$t"
  done
  echo "$best"
}

disk_free_gb() { df -BG --output=avail "$1" 2>/dev/null | tail -1 | tr -dc '0-9'; }

is_wsl() { grep -qi microsoft /proc/version 2>/dev/null; }

report() {
  local brief="$1" warn=()
  local total avail swap_total swap_free swap_used_pct load cores temp temp_label="" repo_free data_free gpu="" gpu_temp=""

  total=$(mem_field MemTotal)
  avail=$(mem_field MemAvailable)
  swap_total=$(mem_field SwapTotal)
  swap_free=$(mem_field SwapFree)
  if [ "$swap_total" -gt 0 ]; then
    swap_used_pct=$(( (swap_total - swap_free) * 100 / swap_total ))
  else
    swap_used_pct=0
  fi
  load=$(cut -d ' ' -f1 /proc/loadavg)
  cores=$(nproc)
  temp=$(max_temp)
  repo_free=$(disk_free_gb "$repo_root")
  data_free=""
  [ -d "$data_dir" ] && data_free=$(disk_free_gb "$data_dir")

  if command -v nvidia-smi >/dev/null 2>&1; then
    gpu=$(nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu \
      --format=csv,noheader,nounits 2>/dev/null | head -1 |
      awk -F', ' '{printf "%s %s/%s MiB, %s%% util, %sC", $1, $2, $3, $4, $5}')
    gpu_temp=$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -dc '0-9')
  fi

  [ "$avail" -lt "$min_avail_mb" ] && warn+=("low free RAM (${avail} MB available)")
  [ "$swap_used_pct" -gt "$max_swap_pct" ] && warn+=("heavy swap use (${swap_used_pct}%)")
  [ -n "$repo_free" ] && [ "$repo_free" -lt "$min_disk_gb" ] && warn+=("low disk on repo drive (${repo_free} GB)")
  [ -n "$data_free" ] && [ "$data_free" -lt "$min_disk_gb" ] && warn+=("low disk on data drive (${data_free} GB)")
  [ -n "$temp" ] && [ "$temp" -gt "$max_temp_c" ] && warn+=("high temperature (${temp} C)")
  [ -n "$gpu_temp" ] && [ "$gpu_temp" -gt "$max_gpu_temp_c" ] && warn+=("high GPU temperature (${gpu_temp} C)")

  if [ "$brief" = "1" ]; then
    [ -n "$temp" ] || temp_label="n/a"
    printf 'sysmon: RAM %s/%s MB free, swap %s%%, load %s/%s, disk %s GB free, temp %s' \
      "$avail" "$total" "$swap_used_pct" "$load" "$cores" "${repo_free:-?}" "${temp_label:-$temp C}"
    [ -n "$gpu" ] && printf ', GPU %s' "$gpu"
    if [ "${#warn[@]}" -gt 0 ]; then printf ' | WARN: %s' "$(IFS=';'; echo "${warn[*]}")"; else printf ' | OK'; fi
    printf '\n'
    return
  fi

  echo "== Belief-Nav system monitor ($(date '+%Y-%m-%d %H:%M:%S')) =="
  echo "Host        : $(hostname)$(is_wsl && echo ' (WSL2)')"
  echo "CPU load    : $load (1 min) on $cores threads"
  echo "Memory      : $avail MB available of $total MB"
  echo "Swap        : ${swap_used_pct}% used of $swap_total MB"
  if [ -n "$temp" ]; then echo "Temperature : ${temp} C (hottest sensor)"; else echo "Temperature : n/a (no CPU sensors visible here)"; fi
  echo "Disk (repo) : ${repo_free:-?} GB free at $repo_root"
  [ -n "$data_free" ] && echo "Disk (data) : $data_free GB free at $data_dir"
  if is_wsl; then
    echo "Note        : inside WSL, df shows the virtual disk size. Check real free space from Windows:"
    echo "              powershell.exe -NoProfile -Command 'Get-PSDrive -PSProvider FileSystem'"
  fi
  [ -n "$gpu" ] && echo "GPU         : $gpu"
  echo "Top memory  :"
  ps -eo rss=,comm= --sort=-rss | head -5 | awk '{printf "  %6d MB  %s\n", $1/1024, $2}'
  if [ "${#warn[@]}" -gt 0 ]; then
    for w in "${warn[@]}"; do echo "WARNING     : $w"; done
    echo "Advice      : close heavy apps (browser tabs, emulator) or wait before starting a heavy job."
  else
    echo "Status      : OK"
  fi
}

case "${1:-}" in
  --brief) report 1 ;;
  --watch)
    interval="${2:-5}"
    while true; do clear; report 0; sleep "$interval"; done
    ;;
  ""|--full) report 0 ;;
  *) echo "usage: $0 [--brief | --watch SECONDS]"; exit 2 ;;
esac
