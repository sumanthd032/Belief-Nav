"""The OCR evidence fit (S10.1, D-0153): ``ocr_eps_read`` and ``ocr_eps_mis``
from the phone's own on-device reads.

The final visit's guidance logs (E-10-14) carry every OCR attempt, empty ones
included. Each log gets its truth from the ARCore window fit
(``integrity.guide_events``); the Kotlin replay runner (``replay ocr``, D-0023)
then sees each attempt from its truth pose, with the phone's own plate
visibility and text matching. Counted here:

- ``ocr_eps_read``: over pairs of an attempt and a plate text in view from
  its truth pose, the share whose text no read of the attempt matched (the
  plate was missed);
- ``ocr_eps_mis``: over pairs of an attempt and a plate text of the map not
  in view, the share that a read of the attempt matched (a plate reported
  that the camera could not read).

These are the two terms of the engine's text likelihood, per plate text as
``bestMatches`` groups plates.

Both with Wilson intervals. The priors (0.05 and 0.01) stay in the map's
client calibration until a fit with enough attempts replaces them.

Run from ``server/`` (replay runner built):
    uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.ocr_fit --out DIR
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from beliefnav_core.config import Config
from beliefnav_eval.engine import _java_env, replay_binary
from beliefnav_eval.integrity import IntegrityConfig, guide_events, read_guide, wilson


class OcrFitConfig(Config):
    bundle: str = "maps/bmsce_pj/bmsce_pj_v8-131ef013/bundle"
    logs: str = "experiments/E-10-14/logs"
    start_floor: int = 5
    wilson_z: float = 1.96
    # The priors of D-0153, for comparison.
    prior_eps_read: float = 0.05
    prior_eps_mis: float = 0.01


def data_root() -> Path:
    return Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()


def checks(bundle: Path, log: Path, start_floor: int) -> list[dict]:
    """``replay ocr`` on one guidance log with its truth."""
    events = guide_events(read_guide(log), start_floor, IntegrityConfig())
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as fh:
        fh.write("".join(e.model_dump_json(exclude_none=True) + "\n" for e in events))
        path = fh.name
    try:
        out = subprocess.run(
            [str(replay_binary()), "ocr", str(bundle), path],
            capture_output=True,
            text=True,
            check=True,
            env=_java_env(),
        ).stdout
    finally:
        os.unlink(path)
    return [json.loads(x) for x in out.splitlines() if x.strip()]


def rate(k: int, n: int, z: float) -> dict:
    return {"k": k, "n": n, "rate": k / n if n else None, "ci": wilson(k, n, z)}


def fit(rows: list[dict], z: float) -> dict:
    in_view = missed = out_view = reported = 0
    for r in rows:
        read = {k for x in r["reads"] for k in x.get("keys", [])}
        seen = set(r["visible_keys"])
        in_view += len(seen)
        missed += len(seen - read)
        out_view += r["map_keys"] - len(seen)
        reported += len(read - seen)
    return {
        "attempts": len(rows),
        "attempts_with_reads": sum(bool(r["reads"]) for r in rows),
        "reads": sum(len(r["reads"]) for r in rows),
        "eps_read": rate(missed, in_view, z),
        "eps_mis": rate(reported, out_view, z),
    }


def run(out: Path, cfg: OcrFitConfig, exp_id: str | None = None) -> dict:
    bundle = data_root() / cfg.bundle
    logs = sorted((data_root() / cfg.logs).glob("guide-*-events.jsonl"))
    per, rows = {}, []
    for p in logs:
        r = checks(bundle, p, cfg.start_floor)
        per[p.name] = fit(r, cfg.wilson_z)
        rows += r
    doc = {
        "config": cfg.model_dump(),
        "pooled": fit(rows, cfg.wilson_z),
        "sessions": per,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "ocr_fit.json").write_text(json.dumps(doc, indent=1) + "\n")
    (out / "checks.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(run_manifest(exp_id, {"ocr_fit": cfg}), out)
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    a = ap.parse_args(argv)
    doc = run(a.out, OcrFitConfig(), a.exp_id)
    print(json.dumps(doc["pooled"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
