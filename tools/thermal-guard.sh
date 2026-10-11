#!/usr/bin/env bash
# Run a long CPU job and pause it while the CPU is too hot.
# The job runs in its own process group; at or above BN_PAUSE_C it is
# stopped (SIGSTOP), at or below BN_RESUME_C it continues (SIGCONT).
# Prints each pause and, at the end, the number of pauses and the peak.
#
# Usage:
#   tools/thermal-guard.sh uv run python -m beliefnav_eval.step3
#
# Settings (environment variables):
#   BN_PAUSE_C  (default 90, the sysmon warning level)
#   BN_RESUME_C (default 75)
#   BN_SENSOR   (default: the k10temp or coretemp sensor, else the first one)
set -uo pipefail

pause_c="${BN_PAUSE_C:-90}"
resume_c="${BN_RESUME_C:-75}"
sensor="${BN_SENSOR:-}"
if [[ -z "$sensor" ]]; then
  for h in /sys/class/hwmon/hwmon*; do
    case "$(cat "$h/name" 2>/dev/null)" in
      k10temp|coretemp) sensor="$h/temp1_input"; break ;;
    esac
  done
fi
if [[ -z "$sensor" ]]; then
  sensor=$(ls /sys/class/thermal/thermal_zone*/temp 2>/dev/null | head -1)
fi
if [[ -z "$sensor" || ! -r "$sensor" ]]; then
  echo "thermal-guard: no temperature sensor found; set BN_SENSOR" >&2
  exit 2
fi
if [[ $# -eq 0 ]]; then
  echo "usage: tools/thermal-guard.sh COMMAND [ARGS...]" >&2
  exit 2
fi

setsid "$@" &
pid=$!
paused=0
pauses=0
peak=0
trap 'kill -CONT -- -"$pid" 2>/dev/null; kill -TERM -- -"$pid" 2>/dev/null' INT TERM
while kill -0 "$pid" 2>/dev/null; do
  t=$(( $(cat "$sensor") / 1000 ))
  (( t > peak )) && peak=$t
  if (( paused == 0 && t >= pause_c )); then
    kill -STOP -- -"$pid"
    paused=1
    pauses=$((pauses + 1))
    echo "$(date +%T) thermal-guard: paused at ${t} C"
  elif (( paused == 1 && t <= resume_c )); then
    kill -CONT -- -"$pid"
    paused=0
    echo "$(date +%T) thermal-guard: resumed at ${t} C"
  fi
  sleep 2
done
wait "$pid"
code=$?
echo "$(date +%T) thermal-guard: exit code $code, $pauses pauses, peak ${peak} C"
exit "$code"
