#!/usr/bin/env bash
# Run one command with the online services stopped (D-0114), so a long
# mapping run gets the whole GPU and every core. The services start again
# when the command ends, also when it fails or is interrupted.
# Usage: tools/with-services-stopped.sh COMMAND [ARGS...]
set -u
if [ "$#" -eq 0 ]; then
    echo "usage: $0 COMMAND [ARGS...]" >&2
    exit 2
fi
services=(beliefnav-api beliefnav-vllm)
restart() {
    systemctl --user start "${services[@]}"
    echo "with-services-stopped: started ${services[*]} at $(date -u +%FT%TZ)"
}
trap restart EXIT
systemctl --user stop "${services[@]}"
echo "with-services-stopped: stopped ${services[*]} at $(date -u +%FT%TZ)"
"$@"
