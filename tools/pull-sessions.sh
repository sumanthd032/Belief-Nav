#!/usr/bin/env bash
# Copies capture sessions from the phone over USB into
# $BELIEFNAV_DATA/sessions/ (docs/08 3), never into the repository.
# Both apps are read: the map-maker app's Capture mode (D-0186) and the
# visitor app's recorded guidance (D-0183). Sessions already on the laptop
# are skipped.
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
dest="$data/sessions"
mkdir -p "$dest"

for app in org.beliefnav.app.mapmaker org.beliefnav.app; do
    src=/sdcard/Android/data/$app/files/sessions
    # An app that is not installed, or has no sessions yet, is skipped.
    found=$("$adb" shell "ls $src 2>/dev/null" | tr -d '\r' || true)
    if [ $# -gt 0 ]; then
        names=$(printf '%s\n' $found | grep -x -F -- "$1" || true)
    else
        names=$found
    fi
    for name in $names; do
        if [ -d "$dest/$name" ]; then
            echo "skip $name (already here)"
            continue
        fi
        "$adb" pull "$src/$name" "$dest/" >/dev/null
        echo "$dest/$name ($(du -sh "$dest/$name" | cut -f1), from $app)"
    done
done
