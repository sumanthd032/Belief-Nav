#!/usr/bin/env bash
# Copies the app's diagnostics reports (capability and T2 JSON files; they
# hold no images and no personal data) from the phone over USB into
# $BELIEFNAV_DATA/device/<model>/, never into the repository.
#
# Usage:
#   tools/pull-device-reports.sh
#
# Environment:
#   ADB            adb binary (default ~/Android/Sdk/platform-tools/adb)
#   BELIEFNAV_DATA data root (default ~/bn-data)
set -euo pipefail

adb="${ADB:-$HOME/Android/Sdk/platform-tools/adb}"
data="${BELIEFNAV_DATA:-$HOME/bn-data}"
src=/sdcard/Android/data/org.beliefnav.app/files/reports

model=$("$adb" shell getprop ro.product.model | tr -d '\r')
dest="$data/device/$model"
mkdir -p "$dest"
"$adb" pull "$src/." "$dest/" >/dev/null
ls -1 "$dest"
