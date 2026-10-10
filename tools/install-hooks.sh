#!/usr/bin/env bash
# Point git at the repository's hook folder. Run once per clone.
set -euo pipefail
repo_root="$(git rev-parse --show-toplevel)"
chmod +x "$repo_root"/tools/hooks/* "$repo_root"/tools/*.sh "$repo_root"/tools/*.py
git -C "$repo_root" config core.hooksPath tools/hooks
echo "Hooks installed: $(git -C "$repo_root" config core.hooksPath)"
