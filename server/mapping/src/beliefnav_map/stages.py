"""The stages of ``beliefnav-map`` in the order they run (docs/08)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from beliefnav_core.config import (
    FeatureConfig,
    KeyframeConfig,
    PairConfig,
    ValidatorConfig,
)
from beliefnav_core.schemas import capture
from beliefnav_map import features, keyframes, pairs, session, validate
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


def run_keyframes(ctx: Context, cfg: KeyframeConfig, out: Path) -> dict[str, Any]:
    kept, stats = [], []
    for d in ctx.sessions:
        k, st = keyframes.select(session.load(d), cfg)
        kept += k
        stats.append(st)
    keyframes.write(kept, out / "keyframes.jsonl")
    path_m = sum(x["path_m"] for x in stats)
    images = sum(x["image_frames"] for x in stats)
    return {
        "sessions": stats,
        "keyframes": len(kept),
        "summary": f"{len(kept)} keyframes from {images} images over {path_m:.0f} m",
    }


def run_features(ctx: Context, cfg: FeatureConfig, out: Path) -> dict[str, Any]:
    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    local = features.extract_local(kfs, cfg, out)
    glob = features.extract_global(kfs, cfg, out)
    return {
        **local,
        **glob,
        "keyframes": len(kfs),
        "summary": f"{len(kfs)} keyframes, median {local['keypoints_median']:.0f} "
        f"keypoints, MegaLoc {glob['global_dim']}-d",
    }


def run_pairs(ctx: Context, cfg: PairConfig, out: Path) -> dict[str, Any]:
    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    desc = np.load(ctx.stage_dir("features") / "global.npy")
    bridges = {
        session.load(d).meta.session_id
        for d in ctx.sessions
        if session.load(d).meta.kind == capture.SessionKind.STAIR_BRIDGE
    }
    found, stats = pairs.select(kfs, desc, bridges, cfg)
    _, names = features.image_names(kfs)
    pairs.write(found, names, out)
    per, gated = stats["per_keyframe"], stats["retrieval_rejected"]["floor"]
    if stats["floor_rule_violations"]:
        raise RuntimeError(
            f"{stats['floor_rule_violations']} pairs break the floor rule"
        )
    return {
        **stats,
        "summary": f"{stats['pairs']} pairs ({per:.1f} per keyframe), {gated} "
        "retrieval pairs gated by floor, 0 floor-rule violations",
    }


def default_stages() -> list[Stage]:
    return [
        Stage("validate", run_validate, ValidatorConfig()),
        Stage("keyframes", run_keyframes, KeyframeConfig(), deps=("validate",)),
        Stage("features", run_features, FeatureConfig(), deps=("keyframes",)),
        Stage("pairs", run_pairs, PairConfig(), deps=("keyframes", "features")),
    ]


def pipeline() -> Pipeline:
    return Pipeline(default_stages())
