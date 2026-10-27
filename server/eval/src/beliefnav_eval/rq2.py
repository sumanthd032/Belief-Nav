"""RQ2, the aliasing-aware belief on field data (docs/09 §3.3, S13.4).

The campus day's walks are replayed through the phone's engine (D-0023)
under FULL and each ablation of ``step2.belief_ablations``, one factor at a
time: the held-out walks and T7 sessions as ``session_replay`` fed them
(their ``*.events.jsonl``, truth from map truth or the ARCore window fit,
scored within ``truth_max_age_s``) and the live reports with queries (their
``live_replay`` event logs). The query schedule is the one FULL's closed
loop chose; an ablation that would have queried at other times is replayed
on the same answers, which the table states. The phone's guidance logs of
the final visit (E-10-14, map v8) join with truth from the ARCore window fit
(``integrity.guide_events``), replayed on their own map.

Per ablation: the integrity-availability curve over ``taus`` (commit
threshold swept with the engine's commit gate opened), misleading and
wrong-floor rates per tick at the deployed threshold with 95% bootstrap
intervals over sessions, time to the first correct commit, and wrong-floor
commit episodes. Cues the recordings do not carry (text, Wi-Fi) leave their
ablation equal to FULL, which is reported as such.

Run from ``server/``:
    uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.rq2 --bundle MAP/bundle --out DIR LOG...
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from beliefnav_core import calibration as cal
from beliefnav_core.config import BeliefConfig, Config
from beliefnav_core.schemas import eventlog as ev
from beliefnav_eval import metrics, runs
from beliefnav_eval.step2 import _belief, belief_ablations

# The event that carries each non-visual cue, and the cue each ablation drops.
CUE_EVENTS = {
    "text": "OcrResult",
    "wifi": "WifiScan",
    "motion": "MotionEvent",
    "floor answer": "UserAction",
}
ABLATED_CUE = {
    "-text": "text",
    "-Wi-Fi": "wifi",
    "-motion": "motion",
    "-floor answer": "floor answer",
}


class Rq2Config(Config):
    truth_max_age_s: float = 2.0  # as session_replay
    taus: tuple[float, ...] = (0.5, 0.7, 0.8, 0.9, 0.95, 0.97, 0.98, 0.99, 0.995)
    bootstrap_resamples: int = 2000
    seed: int = 0


def load(path: Path) -> list:
    return [ev.parse_event(x) for x in path.read_text().splitlines() if x.strip()]


def episodes_wrong_floor(res: runs.SessionResult, tau: float) -> int:
    n, prev = 0, False
    for t in res.ticks:
        bad = metrics.committed_at(t, tau) and not t.floor_correct
        n += bad and not prev
        prev = bad
    return n


def summarize(results: list[runs.SessionResult], cfg: Rq2Config, tau: float) -> dict:
    curve = [vars(metrics.integrity(results, t)) for t in cfg.taus]
    per = [
        (
            sum(metrics.committed_at(t, tau) and not t.correct for t in r.ticks)
            / max(1, len(r.ticks)),
            sum(metrics.committed_at(t, tau) and not t.floor_correct for t in r.ticks)
            / max(1, len(r.ticks)),
        )
        for r in results
        if r.ticks
    ]
    mis = np.array([p[0] for p in per])
    wf = np.array([p[1] for p in per])

    def ci(x):
        if len(x) < 2 or np.allclose(x, x[0]):
            return [float(x.mean()), float(x.mean())] if len(x) else None
        lo, hi = cal.bootstrap_interval(
            x, n_resamples=cfg.bootstrap_resamples, seed=cfg.seed, method="percentile"
        )
        return [float(lo), float(hi)]

    ttc = [metrics.time_to_correct_commit(r, tau) for r in results if r.ticks]
    at = metrics.integrity(results, tau)
    return {
        "tau": tau,
        "availability": at.availability,
        "misleading": at.misleading,
        "misleading_session_mean": float(mis.mean()) if len(mis) else None,
        "misleading_ci_sessions": ci(mis),
        "wrong_floor": at.wrong_floor,
        "wrong_floor_session_mean": float(wf.mean()) if len(wf) else None,
        "wrong_floor_ci_sessions": ci(wf),
        "wrong_floor_episodes": sum(episodes_wrong_floor(r, tau) for r in results),
        "ttc_s_median": float(np.median([x for x in ttc if x is not None]))
        if any(x is not None for x in ttc)
        else None,
        "never_committed_correctly": sum(x is None for x in ttc),
        "curve": curve,
    }


def guide_sessions(guides: list[tuple[Path, int]]) -> dict[str, list]:
    """Guidance logs with truth from the ARCore window fit, by session."""
    from beliefnav_eval.integrity import IntegrityConfig, guide_events, read_guide

    out = {}
    for p, floor in guides:
        events = read_guide(p)
        out[p.name.split(".")[0]] = guide_events(events, floor, IntegrityConfig())
    return out


def run(
    bundle: Path,
    logs: list[Path],
    out: Path,
    cfg: Rq2Config,
    exp_id=None,
    guides: list[tuple[Path, int]] = (),
    guide_bundle: Path | None = None,
) -> dict:
    """``guides``: guidance logs with their start floor, replayed on
    ``guide_bundle`` (their own map version; ``bundle`` when None)."""
    from beliefnav_eval.engine import Engine

    base = BeliefConfig()
    tau = base.commit.min_weight
    groups = [(bundle, {p.name.split(".")[0]: load(p) for p in logs})]
    if guides:
        groups.append((guide_bundle or bundle, guide_sessions(list(guides))))
    events = {k: v for _, g in groups for k, v in g.items()}
    doc: dict = {
        "config": cfg.model_dump(),
        "logs": [str(p) for p in logs],
        "guides": [f"{p}:{f}" for p, f in guides],
        "bundles": sorted({str(b) for b, _ in groups}),
        "rows": {},
    }
    for name, belief in belief_ablations(base).items():
        results = []
        for b, group in groups:
            with Engine(b, _belief(belief, min_weight=0.0), prompts=False) as eng:
                results += [
                    runs.run_open_loop(eng, e, sid, cfg.truth_max_age_s)
                    for sid, e in group.items()
                ]
        doc["rows"][name] = summarize(results, cfg, tau)
        r = doc["rows"][name]
        print(name, {k: r[k] for k in ("availability", "misleading", "wrong_floor")})
    full = doc["rows"]["full"]
    kinds = {type(e).__name__ for es in events.values() for e in es}
    doc["cues_logged"] = {cue: kind in kinds for cue, kind in CUE_EVENTS.items()}
    for name, r in doc["rows"].items():
        r["same_as_full"] = name != "full" and r["curve"] == full["curve"]
        cue = ABLATED_CUE.get(name)
        r["cue_logged"] = None if cue is None else doc["cues_logged"][cue]
    out.mkdir(parents=True, exist_ok=True)
    (out / "rq2.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(run_manifest(exp_id, {"rq2": cfg, "belief": base}), out)
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    ap.add_argument("--guide", action="append", default=[], metavar="EVENTS:FLOOR")
    ap.add_argument("--guide-bundle", type=Path, default=None)
    ap.add_argument("logs", type=Path, nargs="*")
    a = ap.parse_args(argv)
    guides = [(Path(g.rsplit(":", 1)[0]), int(g.rsplit(":", 1)[1])) for g in a.guide]
    run(a.bundle, a.logs, a.out, Rq2Config(), a.exp_id, guides, a.guide_bundle)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
