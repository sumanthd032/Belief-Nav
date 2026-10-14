"""The resumable stage runner of ``beliefnav-map`` (S7.1, docs/08 §10).

A run turns one or more capture sessions into map products in a run folder
(``$BELIEFNAV_DATA/mapping_runs/<run>/`` by default):

    run.json                  inputs, configs and hashes, commit, machine
    stages/<stage>/           the stage's outputs
    stages/<stage>/done.json  fingerprint, config, timing and the stage's result
    report.md                 one line per stage and its key numbers

A stage is skipped when its ``done.json`` carries the fingerprint it would
have now: the hash of its name, code version, config and the fingerprints of
its inputs (the sessions for the first stage, the upstream stages after
that). Any change upstream therefore reruns everything after it, and nothing
else.
"""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from beliefnav_core.config.base import Config, canonical_hash
from beliefnav_core.experiment import git_state
from beliefnav_core.paths import data_root


@dataclass(frozen=True)
class Stage:
    name: str
    run: Callable[[Context, Config, Path], dict[str, Any]]
    config: Config
    deps: tuple[str, ...] = ()
    # Bump when the stage's code changes what it writes, so caches are redone.
    version: int = 1


@dataclass
class Context:
    run_dir: Path
    sessions: list[Path]
    results: dict[str, dict[str, Any]] = field(default_factory=dict)

    def stage_dir(self, name: str) -> Path:
        return self.run_dir / "stages" / name


@dataclass
class Outcome:
    name: str
    status: str  # "ran", "cached" or "failed"
    seconds: float
    result: dict[str, Any]
    error: str | None = None


def session_fingerprint(d: Path) -> str:
    """Content hash of a session's metadata and frame log, plus the names and
    sizes of its other files (hashing every image would take too long). A
    plain video file is hashed whole."""
    h = hashlib.sha256()
    if d.is_file():
        with d.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()
    for name in ("session.json", "frames.jsonl", "annotations.jsonl"):
        p = d / name
        h.update(name.encode())
        h.update(p.read_bytes() if p.exists() else b"")
    for p in sorted(x for x in d.rglob("*") if x.is_file()):
        if p.parent.name not in ("validation",):
            h.update(f"{p.relative_to(d)}:{p.stat().st_size}".encode())
    return h.hexdigest()


def fingerprint(stage: Stage, inputs: list[str]) -> str:
    return canonical_hash(
        {
            "stage": stage.name,
            "version": stage.version,
            "config": stage.config.config_hash(),
            "inputs": inputs,
        }
    )


class Pipeline:
    def __init__(self, stages: list[Stage]):
        names = [s.name for s in stages]
        if len(set(names)) != len(names):
            raise ValueError("stage names must be unique")
        for s in stages:
            for d in s.deps:
                if d not in names[: names.index(s.name)]:
                    raise ValueError(
                        f"{s.name} depends on {d}, which does not run before it"
                    )
        self.stages = stages

    def run(
        self,
        run_dir: Path,
        sessions: list[Path],
        until: str | None = None,
        force: tuple[str, ...] = (),
    ) -> list[Outcome]:
        run_dir.mkdir(parents=True, exist_ok=True)
        ctx = Context(run_dir, [Path(s).expanduser().resolve() for s in sessions])
        session_fps = [session_fingerprint(s) for s in ctx.sessions]
        fps: dict[str, str] = {}
        outcomes: list[Outcome] = []
        self._manifest(ctx, session_fps)
        for stage in self.stages:
            inputs = [fps[d] for d in stage.deps] if stage.deps else session_fps
            fp = fingerprint(stage, inputs)
            fps[stage.name] = fp
            out = ctx.stage_dir(stage.name)
            done = out / "done.json"
            cached = json.loads(done.read_text()) if done.exists() else None
            if cached and cached["fingerprint"] == fp and stage.name not in force:
                ctx.results[stage.name] = cached["result"]
                outcomes.append(Outcome(stage.name, "cached", 0.0, cached["result"]))
            else:
                if out.exists():
                    shutil.rmtree(out)
                out.mkdir(parents=True)
                t0 = time.time()
                started = datetime.now(UTC).isoformat(timespec="seconds")
                try:
                    result = stage.run(ctx, stage.config, out)
                except Exception as e:
                    outcomes.append(
                        Outcome(stage.name, "failed", time.time() - t0, {}, repr(e))
                    )
                    self._report(ctx, outcomes)
                    raise
                seconds = time.time() - t0
                done.write_text(
                    json.dumps(
                        {
                            "fingerprint": fp,
                            "stage_version": stage.version,
                            "config": stage.config.model_dump(mode="json"),
                            "started_at": started,
                            "seconds": seconds,
                            "result": result,
                        },
                        indent=2,
                        default=str,
                    )
                    + "\n",
                    encoding="utf-8",
                )
                ctx.results[stage.name] = result
                outcomes.append(Outcome(stage.name, "ran", seconds, result))
            if stage.name == until:
                break
        self._report(ctx, outcomes)
        return outcomes

    def _manifest(self, ctx: Context, session_fps: list[str]) -> None:
        configs = {s.name: s.config for s in self.stages}
        manifest = {
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "git": git_state(),
            "machine": {
                "hostname": platform.node(),
                "platform": platform.platform(),
                "python": platform.python_version(),
            },
            "command": " ".join(sys.argv),
            "sessions": [
                {"path": str(p), "fingerprint": f}
                for p, f in zip(ctx.sessions, session_fps, strict=True)
            ],
            "stages": [
                {"name": s.name, "version": s.version, "deps": list(s.deps)}
                for s in self.stages
            ],
            "configs": {k: c.model_dump(mode="json") for k, c in configs.items()},
            "config_hashes": {k: c.config_hash() for k, c in configs.items()},
        }
        (ctx.run_dir / "run.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )

    def _report(self, ctx: Context, outcomes: list[Outcome]) -> None:
        lines = [
            f"# Mapping run `{ctx.run_dir.name}`",
            "",
            f"{len(ctx.sessions)} session(s): "
            + ", ".join(f"`{p.name}`" for p in ctx.sessions),
            "",
            "| stage | status | seconds | result |",
            "|---|---|---|---|",
        ]
        for o in outcomes:
            summary = o.error or o.result.get("summary", "")
            lines.append(f"| {o.name} | {o.status} | {o.seconds:.1f} | {summary} |")
        (ctx.run_dir / "report.md").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )


def default_run_dir(name: str) -> Path:
    return data_root() / "mapping_runs" / name
