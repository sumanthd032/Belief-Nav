#!/usr/bin/env bash
# Link the BeliefNav systemd user units into place and start them.
# They keep running without a login session only with linger on:
#   sudo loginctl enable-linger "$USER"
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.config/systemd/user"
for unit in beliefnav-vllm.service beliefnav-api.service bn-quicktunnel.service; do
    ln -sf "$here/systemd/$unit" "$HOME/.config/systemd/user/$unit"
done
systemctl --user daemon-reload
systemctl --user enable --now beliefnav-vllm.service beliefnav-api.service bn-quicktunnel.service
systemctl --user --no-pager status beliefnav-vllm.service beliefnav-api.service bn-quicktunnel.service | head -30
