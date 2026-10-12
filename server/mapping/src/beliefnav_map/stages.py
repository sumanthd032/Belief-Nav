"""The stages of ``beliefnav-map`` in the order they run (docs/08)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from beliefnav_core.config import ValidatorConfig
from beliefnav_map import session, validate
from beliefnav_map.pipeline import Context, Pipeline, Stage


def run_validate(ctx: Context, cfg: ValidatorConfig, out: Path) -> dict[str, Any]:
    """Validate every session; a failed session stops the run."""
    rows = []
    for d in ctx.sessions:
        r = validate.validate(session.load(d), cfg)
        validate.write(r, out, cfg)
        rows.append({"session": r.session_id, "status": r.status})
    failed = [x["session"] for x in rows if x["status"] == validate.FAIL]
    if failed:
        raise RuntimeError(f"sessions failed validation: {', '.join(failed)}")
    counts = {
        s: sum(x["status"] == s for x in rows) for s in (validate.PASS, validate.WARN)
    }
    return {
        "sessions": rows,
        "summary": f"{counts['PASS']} pass, {counts['WARN']} with warnings",
    }


def default_stages() -> list[Stage]:
    return [Stage("validate", run_validate, ValidatorConfig())]


def pipeline() -> Pipeline:
    return Pipeline(default_stages())
