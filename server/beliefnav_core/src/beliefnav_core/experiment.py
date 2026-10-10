"""The ``run.json`` record every experiment writes (EXPERIMENTS.md, rule 2)."""

from __future__ import annotations

import json
import platform
import re
import subprocess
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from beliefnav_core.config.base import Config, canonical_hash
from beliefnav_core.paths import data_root, repo_root

EXPERIMENT_ID = re.compile(r"^E-\d{2}-\d{2}$")


def _git(*args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo_root()), *args], capture_output=True, text=True
    )
    return out.stdout.strip() if out.returncode == 0 else ""


def git_state() -> dict[str, Any]:
    return {
        "commit": _git("rev-parse", "HEAD"),
        "dirty": bool(_git("status", "--porcelain")),
    }


def run_manifest(
    experiment_id: str,
    configs: Mapping[str, Config],
    command: str | None = None,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Everything needed to reproduce a run: commit, full configs and hashes,
    machine and command. ``extra`` holds map version, model hashes, prompt
    template and calibrator versions, and the data split when they apply."""
    if not EXPERIMENT_ID.match(experiment_id):
        raise ValueError(f"experiment id {experiment_id!r} is not E-<step>-<nn>")
    hashes = {name: c.config_hash() for name, c in configs.items()}
    return {
        "experiment_id": experiment_id,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git": git_state(),
        "machine": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "python": platform.python_version(),
        },
        "command": command if command is not None else " ".join(sys.argv),
        "configs": {name: c.model_dump(mode="json") for name, c in configs.items()},
        "config_hashes": hashes,
        "config_hash": canonical_hash(hashes),
        **dict(extra or {}),
    }


def experiment_dir(experiment_id: str) -> Path:
    return data_root() / "experiments" / experiment_id


def write_run_json(manifest: Mapping[str, Any], out_dir: Path | None = None) -> Path:
    out_dir = out_dir or experiment_dir(manifest["experiment_id"])
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "run.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path
