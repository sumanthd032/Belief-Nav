"""S13.5: integrity with and without the multi-cue belief (docs/09 §3.6),
and calibration transfer from floor 5 to floor 6 (§3.8).

Integrity: ``beliefnav_eval.integrity`` on the campus recordings (the RQ2
logs, with the final visit's guidance logs on map v8) under FULL and under a
belief without the multi-cue machinery: one
hypothesis and the visual fixes only (every non-visual cue weighted 0).

Transfer: ``p_correct`` was fitted on floor 5 queries only (E-09-05). Its
reliability on the server answers of the campus day's walks, judged against
map truth (``session_fixes``), is split by the floor the person was on: the
floor 6 answers are the held-out floor. The need service's conformal
thresholds already transfer from the simulated building to PJ (E-12-04).

Run from ``server/``:
    uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.s13_5 --out DIR
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np

from beliefnav_core import calibration as cal
from beliefnav_core.config import BeliefConfig, Config, FusionConfig, MixtureConfig


class S135Config(Config):
    bundle: str = "maps/bmsce_pj/bmsce_pj_v3-ccfe7001/bundle"
    fixes: tuple[str, ...] = (
        "experiments/s10_session_fixes",
        "experiments/s10_t7_t8_fixes",
    )
    ece_bins: int = 10
    # The final visit's guidance logs (E-10-14), on their own map, start floor.
    visit_bundle: str = "maps/bmsce_pj/bmsce_pj_v8-131ef013/bundle"
    visit_logs: str = "experiments/E-10-14/logs"
    visit_start_floor: int = 5


def data_root() -> Path:
    return Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()


def single_visual(base: BeliefConfig) -> BeliefConfig:
    return base.model_copy(
        update={
            "mixture": MixtureConfig(max_hypotheses=1),
            "fusion": FusionConfig(
                beta_text=0.0,
                beta_wifi=0.0,
                beta_motion=0.0,
                beta_map=0.0,
                beta_answer=0.0,
            ),
        }
    )


def transfer(cfg: S135Config) -> dict:
    """Reliability per floor, judged against map truth where it exists and,
    for every answer, against the ARCore window fit (``session_fixes.label``
    without truth): map truth has no floor 6 frames, so the held-out floor
    is judged by the window fit only."""
    import copy

    from beliefnav_eval.session_fixes import SessionFixesConfig, label

    acc: dict[tuple[str, int], tuple[list, list]] = {}
    for d in cfg.fixes:
        rows = [
            json.loads(x)
            for x in (data_root() / d / "fixes.jsonl").read_text().splitlines()
            if x.strip()
        ]
        window = []
        for sid in sorted({r["session"] for r in rows}):
            one = sorted(
                (copy.deepcopy(r) for r in rows if r["session"] == sid),
                key=lambda r: r["t_ns"],
            )
            label(one, SessionFixesConfig())
            window += one
        for ref, rs in (("map truth", rows), ("window fit", window)):
            for r in rs:
                hs = r.get("hypotheses") or []
                if not hs or hs[0].get("correct") is None:
                    continue
                if ref == "map truth" and not r.get("has_reference"):
                    continue
                p, y = acc.setdefault((ref, int(r["floor_from_height"])), ([], []))
                p.append(float(hs[0]["p_correct"]))
                y.append(bool(hs[0]["correct"]))
    out = {}
    for (ref, f), (p, y) in sorted(acc.items()):
        p, y = np.array(p), np.array(y, dtype=np.float64)
        out[f"{ref}, floor {f}"] = {
            "n": len(p),
            "accuracy": float(y.mean()),
            "mean_p": float(p.mean()),
            "ece": float(cal.reliability_curve(p, y, cfg.ece_bins).ece),
            "role": "fitted floor" if f == 5 else "held-out floor",
        }
    return out


def visit_guides(cfg: S135Config) -> list[tuple[Path, int]]:
    d = data_root() / cfg.visit_logs
    return [(p, cfg.visit_start_floor) for p in sorted(d.glob("guide-*-events.jsonl"))]


def run(out: Path, logs: list[Path], cfg: S135Config, exp_id=None) -> dict:
    from beliefnav_eval.integrity import IntegrityConfig
    from beliefnav_eval.integrity import run as integrity

    bundle = data_root() / cfg.bundle
    base = BeliefConfig()
    rows = {}
    for name, belief in (("full", base), ("single visual", single_visual(base))):
        d = integrity(
            bundle,
            out / name.replace(" ", "_"),
            IntegrityConfig(),
            logs,
            visit_guides(cfg),
            belief=belief,
            guide_bundle=data_root() / cfg.visit_bundle,
        )
        rows[name] = d["pooled"]
    doc = {
        "config": cfg.model_dump(),
        "logs": [str(p) for p in logs],
        "guides": [str(p) for p, _ in visit_guides(cfg)],
        "integrity": rows,
        "transfer_p_correct": transfer(cfg),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "s13_5.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(run_manifest(exp_id, {"s13_5": cfg, "belief": base}), out)
    return doc


def main(argv: list[str] | None = None) -> int:
    from beliefnav_eval.tables import replay_logs

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    a = ap.parse_args(argv)
    doc = run(a.out, replay_logs(), S135Config(), a.exp_id)
    print(json.dumps({k: v for k, v in doc.items() if k != "config"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
