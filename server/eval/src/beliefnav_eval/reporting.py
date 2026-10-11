"""Shared helpers for step evaluations: run records and Markdown reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from beliefnav_core.config.base import Config
from beliefnav_core.experiment import experiment_dir, run_manifest, write_run_json


def record(
    exp_id: str, configs: dict[str, Config], metrics_doc: dict, extra: dict
) -> Path:
    out = experiment_dir(exp_id)
    out.mkdir(parents=True, exist_ok=True)
    write_run_json(run_manifest(exp_id, configs, extra=extra), out)
    (out / "metrics.json").write_text(
        json.dumps(metrics_doc, indent=2) + "\n", encoding="utf-8"
    )
    return out


class Report:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self, *lines: str) -> None:
        self.lines.extend(lines)

    def table(self, header: list[str], rows: list[list[Any]]) -> None:
        self.lines.append("| " + " | ".join(header) + " |")
        self.lines.append("|" + "---|" * len(header))
        for r in rows:
            self.lines.append("| " + " | ".join(str(c) for c in r) + " |")
        self.lines.append("")


def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"
