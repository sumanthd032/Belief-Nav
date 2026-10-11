#!/usr/bin/env bash
# Copies capture sessions from the phone over USB into
# $BELIEFNAV_DATA/sessions/ (docs/08 3), never into the repository.
# Sessions already on the laptop are skipped.
#
# Usage:
#   tools/pull-sessions.sh            every session on the phone
#   tools/pull-sessions.sh SESSION    one folder, for example session_20261011T132058Z-SM-A566E
#
# Environment:
#   ADB            adb binary (default ~/Android/Sdk/platform-tools/adb)
#   BELIEFNAV_DATA data root (default ~/bn-data)
set -euo pipefail

adb="${ADB:-$HOME/Android/Sdk/platform-tools/adb}"
data="${BELIEFNAV_DATA:-$HOME/bn-data}"
src=/sdcard/Android/data/org.beliefnav.app/files/sessions
dest="$data/sessions"
mkdir -p "$dest"

if [ $# -gt 0 ]; then
    names="$1"
else
    names=$("$adb" shell ls "$src" | tr -d '\r')
fi
for name in $names; do
    if [ -d "$dest/$name" ]; then
        echo "skip $name (already here)"
        continue
    fi
    "$adb" pull "$src/$name" "$dest/" >/dev/null
    echo "$dest/$name ($(du -sh "$dest/$name" | cut -f1))"
done
