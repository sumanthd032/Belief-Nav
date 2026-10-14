#!/usr/bin/env bash
# T5 connectivity map (docs/17 T5, D-0081). A small logger runs on the phone
# and writes one line every few seconds: the Wi-Fi access point, its signal,
# and the time to open a TCP connection to the server. It keeps running after
# the USB cable is unplugged, so it can ride along with the field tests.
#
# Usage:
#   tools/t5-logger.sh start [SECONDS]   start on the phone over USB (default 10800, 3 h)
#   tools/t5-logger.sh stop              stop it
#   tools/t5-logger.sh pull              copy the logs to the laptop, then delete them on the phone
#   tools/t5-logger.sh summary FILE...   round trips per access point, failures and dead zones
#
# Environment:
#   ADB            adb binary (default ~/Android/Sdk/platform-tools/adb)
#   BELIEFNAV_DATA data root (default ~/bn-data); logs go to experiments/t5/
#   BN_T5_HOST, BN_T5_PORT   server address (default 10.127.10.230:8443)
#   BN_T5_INTERVAL_S         seconds between samples (default 2)
#   BN_T5_TIMEOUT_S          connection timeout (default 3)
#
# The connection time includes the start-up cost of nc on the phone (40 to
# 80 ms on the A56). The logger measures that cost against a closed local port
# every 30 samples, and the summary subtracts it, so its numbers are estimates.
set -euo pipefail

adb="${ADB:-$HOME/Android/Sdk/platform-tools/adb}"
data="${BELIEFNAV_DATA:-$HOME/bn-data}"
host="${BN_T5_HOST:-10.127.10.230}"
port="${BN_T5_PORT:-8443}"
interval_s="${BN_T5_INTERVAL_S:-2}"
timeout_s="${BN_T5_TIMEOUT_S:-3}"
phone_dir=/data/local/tmp
phone_script="$phone_dir/bn_t5_logger.sh"
dest="$data/experiments/t5"

phone_logger() {
    cat <<'EOF'
#!/system/bin/sh
# Arguments: HOST PORT SECONDS INTERVAL TIMEOUT. Written by tools/t5-logger.sh.
H=$1; P=$2; INTERVAL=$4; TIMEOUT=$5
OUT=/data/local/tmp/bn_t5_$(date +%Y%m%d_%H%M%S).tsv
END=$(( $(date +%s) + $3 ))
printf 'wall_ms\tboot_s\tbssid\trssi\tfreq\tconnect_us\tnc_base_us\tok\n' > "$OUT"
# The phone's sh has 32-bit arithmetic: time differences use the last nine
# digits of the microsecond clock, which wrap every 1000 s.
us9() { t=$(date +%s%N); t=${t%???}; echo "${t#"${t%?????????}"}"; }
dt() { d=$(( 10#$2 - 10#$1 )); [ "$d" -lt 0 ] && d=$((d + 1000000000)); echo "$d"; }
base=0
n=0
while [ "$(date +%s)" -lt "$END" ]; do
  if [ $((n % 30)) -eq 0 ]; then
    a=$(us9); nc -z -w 1 127.0.0.1 1 >/dev/null 2>&1; b=$(us9)
    base=$(dt "$a" "$b")
  fi
  w=$(cmd wifi status 2>/dev/null | grep -m1 'WifiInfo:')
  bssid=$(echo "$w" | sed -n 's/.* BSSID: \([^,]*\),.*/\1/p')
  rssi=$(echo "$w" | sed -n 's/.* RSSI: \([^,]*\),.*/\1/p')
  freq=$(echo "$w" | sed -n 's/.* Frequency: \([^,]*\),.*/\1/p')
  up=$(cut -d' ' -f1 /proc/uptime)
  wall=$(date +%s%N); wall=${wall%??????}
  a=$(us9); nc -z -w "$TIMEOUT" "$H" "$P" >/dev/null 2>&1; ok=$?; b=$(us9)
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$wall" "$up" \
    "${bssid:-none}" "${rssi:-none}" "${freq:-none}" "$(dt "$a" "$b")" "$base" "$ok" >> "$OUT"
  n=$((n + 1))
  sleep "$INTERVAL"
done
EOF
}

summary() {
    python3 - "$@" <<'EOF'
import csv
import sys

# A dead zone is a run of failed samples; recovery is the time from its first
# failure to the next success.
def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, round(p * (len(v) - 1)))]

for path in sys.argv[1:]:
    rows = list(csv.DictReader(open(path), delimiter="\t"))
    if not rows:
        print(f"{path}: empty")
        continue
    span = float(rows[-1]["boot_s"]) - float(rows[0]["boot_s"])
    fails = sum(r["ok"] != "0" for r in rows)
    print(f"{path}: {len(rows)} samples over {span / 60:.1f} min, {fails} failed")
    by_ap = {}
    for r in rows:
        by_ap.setdefault(r["bssid"], []).append(r)
    for ap, rs in sorted(by_ap.items(), key=lambda kv: -len(kv[1])):
        ok = [(int(r["connect_us"]) - int(r["nc_base_us"])) / 1000 for r in rs if r["ok"] == "0"]
        rssi = [int(r["rssi"]) for r in rs if r["rssi"].lstrip("-").isdigit()]
        line = f"  {ap}: n={len(rs)} failed={len(rs) - len(ok)}"
        if ok:
            line += f" connect p50={q(ok, .5):.1f} p90={q(ok, .9):.1f} max={max(ok):.1f} ms"
        if rssi:
            line += f", RSSI {min(rssi)} to {max(rssi)} dBm"
        print(line)
    start = None
    for r in rows:
        t = float(r["boot_s"])
        if r["ok"] != "0" and start is None:
            start = t
        elif r["ok"] == "0" and start is not None:
            print(f"  dead zone at boot {start:.1f} s: recovered after {t - start:.1f} s")
            start = None
    if start is not None:
        print(f"  dead zone at boot {start:.1f} s: no recovery before the log ended")
EOF
}

case "${1:-}" in
    start)
        seconds="${2:-10800}"
        tmp=$(mktemp)
        phone_logger > "$tmp"
        "$adb" push "$tmp" "$phone_script" >/dev/null 2>&1
        rm -f "$tmp"
        # The whole command is redirected, so adb returns at once and the
        # logger, in its own session, survives unplugging the cable.
        "$adb" shell "setsid nohup sh $phone_script $host $port $seconds $interval_s $timeout_s </dev/null >/dev/null 2>&1 &"
        sleep 3
        "$adb" shell "ps -A -o PID,ARGS | grep '[b]n_t5_logger' || echo 'logger did not start'"
        ;;
    stop)
        # The bracket keeps the pattern from matching this shell's own command
        # line. The logger exits once its current sleep or nc call returns.
        "$adb" shell "pkill -f '[b]n_t5_logger.sh'; for i in 1 2 3 4 5; do sleep 1; ps -A -o ARGS | grep -q '[b]n_t5_logger' || break; done; ps -A -o ARGS | grep -q '[b]n_t5_logger' && echo 'still running' || echo stopped"
        ;;
    pull)
        mkdir -p "$dest"
        for f in $("$adb" shell "ls $phone_dir/bn_t5_*.tsv 2>/dev/null" | tr -d '\r'); do
            "$adb" pull "$f" "$dest/" >/dev/null 2>&1
            "$adb" shell rm "$f"
            echo "$dest/$(basename "$f")"
        done
        ;;
    summary)
        shift
        summary "$@"
        ;;
    *)
        sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
        exit 2
        ;;
esac
