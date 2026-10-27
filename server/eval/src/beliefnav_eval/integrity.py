"""Integrity report (S11.5, docs/09 §3.6, D-0109).

How often the belief is committed and wrong, split as D-0109 asks into a
wrong floor and a wrong place on the right floor (horizontal error above the
alert limit, look-alike spots within a floor included), with Wilson intervals,
per committed tick and per committed episode (a run of committed ticks). Each
committed tick also gives a point of the Stanford-style diagram: its error
against its protection level (the engine's 95% horizontal error bound,
``horizontal_error_m``). An error above the protection level is misleading;
above the alert limit while the protection level is within it, hazardously
misleading.

Three kinds of sessions, each run through the Kotlin engine (D-0023) with the
truth joined by time:
- replay event logs that carry ``ground_truth`` (the simulator);
- the phone's guidance event logs (``*-events.jsonl``): the floor from the
  ARCore height and the session's start floor, the place from a heading and
  offset fitted to the right-floor answers (``session_fixes.reference_poses``);
- live localization reports (``live-*.json``), as ``live_replay`` reads them.

Run from ``server/``:
    uv run --env-file ~/.config/beliefnav/server.env python -m \\
        beliefnav_eval.integrity --bundle MAP_DIR --out DIR \\
        [--log LOG...] [--guide EVENTS:START_FLOOR...] [--live REPORT...]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import Config
from beliefnav_core.schemas import eventlog as ev
from beliefnav_eval import runs
from beliefnav_eval.session_fixes import (
    SessionFixesConfig,
    height_floors,
    reference_poses,
)


class IntegrityConfig(Config):
    """Settings of the integrity report (docs/09 §3.6)."""

    # A committed camera farther than this from the truth misleads (docs/09 §3.1).
    alert_limit_m: float = runs.ALERT_LIMIT_M
    # Two-sided 95% Wilson intervals.
    wilson_z: float = 1.96
    # Recorded sessions and their replays have truth only at queries: ticks
    # are scored within this of the latest one (simulator logs, with truth
    # at every pose, are not affected).
    truth_max_age_s: float = 3.0
    # Guidance logs: storey height for floors from the ARCore height (floor 5
    # to 6 in map v3) and the p_correct an answer needs to shape the reference.
    storey_m: float = 3.69
    reference_min_p: float = 0.5


def wilson(k: int, n: int, z: float) -> tuple[float, float] | None:
    """Wilson score interval for k successes in n trials, or None for n = 0."""
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def read_guide(path: Path) -> list:
    """A guidance event log. The app's logs of 2026-10-27 (E-10-14) leave
    ``device`` and ``app_version`` of ``session_start`` empty, which the
    schema refuses; they are taken from the log's ``-summary.json``."""
    lines = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    summary = path.with_name(path.name.replace("-events.jsonl", "-summary.json"))
    for d in lines:
        if d.get("type") == "session_start" and summary.exists():
            s = json.loads(summary.read_text())
            for k in ("device", "app_version"):
                if not d.get(k) and s.get(k):
                    d[k] = s[k]
    return [ev.parse_event(json.dumps(d)) for d in lines]


def guide_events(events: list, start_floor: int, cfg: IntegrityConfig) -> list:
    """A guidance log with ``ground_truth`` at its query frames (module doc)."""
    sent = {e.request_id: e for e in events if isinstance(e, ev.LocalizeSent)}
    answers = {
        e.request_id: e
        for e in events
        if isinstance(e, ev.LocalizeResult) and e.response is not None
    }
    poses = [e for e in events if isinstance(e, ev.ArPose)]
    if not poses or not sent:
        return events
    y0 = fr.from_row_major(poses[0].T_A_Cgl)[1, 3]
    frames = sorted(sent.values(), key=lambda e: e.frame_t_ns)
    t_a = [fr.from_row_major(s.T_A_Cgl) for s in frames]
    floors = height_floors(
        np.array([t[1, 3] for t in t_a]), float(y0), start_floor, cfg.storey_m
    )
    tops: list[np.ndarray | None] = []
    for s, f in zip(frames, floors, strict=True):
        a = answers.get(s.request_id)
        h = a.response.hypotheses[0] if a and a.response.hypotheses else None
        ok = h is not None and h.floor == f and h.p_correct >= cfg.reference_min_p
        tops.append(fr.from_row_major(h.T_M_Ccv)[:3, 3] if ok else None)
    t_a_cv = [fr.cv_from_gl(t) for t in t_a]
    refs = reference_poses(t_a_cv, tops, SessionFixesConfig())
    truth = [
        ev.GroundTruth(
            t_ns=s.frame_t_ns,
            source=ev.TruthSource.SURVEYED,
            floor=int(f),
            T_M_A=fr.to_row_major(ref @ fr.se3_inverse(cv)),
        )
        for s, f, ref, cv in zip(frames, floors, refs, t_a_cv, strict=True)
        if ref is not None
    ]
    # Truth goes just before the event at its time, so the scorer has it for
    # that tick, but never before the session starts.
    order = {
        id(e): (e.t_ns, -1 if isinstance(e, ev.SessionStart) else 1, k)
        for k, e in enumerate(events)
    }
    order.update({id(g): (g.t_ns, 0, k) for k, g in enumerate(truth)})
    return sorted([*events, *truth], key=lambda e: order[id(e)])


def score(res: runs.SessionResult, cfg: IntegrityConfig) -> dict:
    """Committed-tick and committed-episode counts of one session."""
    ticks = res.ticks
    committed = [t for t in ticks if t.committed]

    def wrong_floor(t: runs.Tick) -> bool:
        return not t.floor_correct

    def wrong_place(t: runs.Tick) -> bool:
        return t.floor_correct and t.error_m > cfg.alert_limit_m

    episodes: list[list[runs.Tick]] = []
    run: list[runs.Tick] = []
    for t in ticks:
        if t.committed:
            run.append(t)
        elif run:
            episodes.append(run)
            run = []
    if run:
        episodes.append(run)
    with_pl = [t for t in committed if t.pl_m is not None and math.isfinite(t.error_m)]
    return {
        "ticks": len(ticks),
        "committed_ticks": len(committed),
        "wrong_floor_ticks": sum(map(wrong_floor, committed)),
        "wrong_place_ticks": sum(map(wrong_place, committed)),
        "episodes": len(episodes),
        "wrong_floor_episodes": sum(any(map(wrong_floor, e)) for e in episodes),
        "wrong_place_episodes": sum(any(map(wrong_place, e)) for e in episodes),
        # A wrong floor misleads at floor level whatever the horizontal error.
        "misleading_ticks": sum(
            1 for t in with_pl if not t.floor_correct or t.error_m > t.pl_m
        ),
        "hazardous_ticks": sum(
            1
            for t in with_pl
            if (t.error_m > cfg.alert_limit_m or not t.floor_correct)
            and t.pl_m <= cfg.alert_limit_m
        ),
        "stanford": [[round(t.error_m, 3), round(t.pl_m, 3)] for t in with_pl],
    }


def pooled(sessions: dict[str, dict], cfg: IntegrityConfig) -> dict:
    keys = [k for k in next(iter(sessions.values())) if k != "stanford"]
    tot = {k: sum(s[k] for s in sessions.values()) for k in keys}
    z = cfg.wilson_z
    out = dict(tot)
    out["availability"] = (
        tot["committed_ticks"] / tot["ticks"] if tot["ticks"] else None
    )
    for kind in ("wrong_floor", "wrong_place"):
        out[f"{kind}_tick_rate"] = (
            tot[f"{kind}_ticks"] / tot["committed_ticks"]
            if tot["committed_ticks"]
            else None
        )
        out[f"{kind}_tick_ci"] = wilson(tot[f"{kind}_ticks"], tot["committed_ticks"], z)
        out[f"{kind}_episode_rate"] = (
            tot[f"{kind}_episodes"] / tot["episodes"] if tot["episodes"] else None
        )
        out[f"{kind}_episode_ci"] = wilson(tot[f"{kind}_episodes"], tot["episodes"], z)
    return out


def stanford_plot(points: list[list[float]], alert_m: float, path: Path) -> None:
    """Error against protection level for committed ticks (docs/09 §3.6)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    if points:
        e, pl = np.array(points).T
        ax.scatter(pl, e, s=6, alpha=0.5)
    top = max([alert_m * 2, *(max(p) for p in points)]) if points else alert_m * 2
    ax.plot([0, top], [0, top], lw=0.8, color="black")
    ax.axhline(alert_m, lw=0.8, ls="--", color="grey")
    ax.axvline(alert_m, lw=0.8, ls="--", color="grey")
    ax.set_xlim(0, top)
    ax.set_ylim(0, top)
    ax.set_xlabel("protection level (m)")
    ax.set_ylabel("horizontal error (m)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run(
    bundle: Path,
    out: Path,
    cfg: IntegrityConfig,
    logs: list[Path] = (),
    guides: list[tuple[Path, int]] = (),
    lives: list[Path] = (),
    exp_id: str | None = None,
    belief=None,
    guide_bundle: Path | None = None,
) -> dict:
    """``belief``: a ``BeliefConfig`` to run instead of the default (S13.5:
    without the multi-cue belief). ``guide_bundle``: the map the guidance
    logs were recorded on, when it is not ``bundle``."""
    from beliefnav_eval.engine import Engine
    from beliefnav_eval.live_replay import LiveReplayConfig, events_of
    from beliefnav_eval.live_replay import load as load_live

    jobs: list[tuple[str, list, float | None]] = []
    guide_jobs: list[tuple[str, list, float | None]] = []
    for p in logs:
        jobs.append(
            (
                p.stem,
                [ev.parse_event(x) for x in p.read_text().splitlines() if x.strip()],
                cfg.truth_max_age_s,
            )
        )
    for p, floor in guides:
        events = read_guide(p)
        guide_jobs.append(
            (p.stem, guide_events(events, floor, cfg), cfg.truth_max_age_s)
        )
    empty = []
    for p in lives:
        rep = load_live(p)
        if not rep["records"]:  # started and stopped without a query
            empty.append(str(p))
            continue
        events, _ = events_of(rep, LiveReplayConfig())
        jobs.append((p.stem, events, cfg.truth_max_age_s))

    sessions: dict[str, dict] = {}
    configs = {"belief": belief.model_dump(mode="json")} if belief else None
    groups = [(bundle, jobs), (guide_bundle or bundle, guide_jobs)]
    for b, group in groups:
        if not group:
            continue
        with Engine(b, configs, prompts=False) as eng:
            for name, events, age in group:
                sessions[name] = score(runs.run_open_loop(eng, events, name, age), cfg)
    out.mkdir(parents=True, exist_ok=True)
    points = [p for s in sessions.values() for p in s["stanford"]]
    stanford_plot(points, cfg.alert_limit_m, out / "stanford.png")
    doc = {
        "config": cfg.model_dump(),
        "bundle": str(bundle),
        "guide_bundle": str(guide_bundle or bundle),
        "pooled": pooled(sessions, cfg),
        "empty_reports": empty,
        "sessions": {
            k: {x: y for x, y in v.items() if x != "stanford"}
            for k, v in sessions.items()
        },
    }
    (out / "metrics.json").write_text(json.dumps(doc, indent=1) + "\n")
    (out / "stanford.json").write_text(json.dumps(points) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                exp_id,
                {"integrity": cfg},
                extra={
                    "bundle": str(bundle),
                    "logs": [str(p) for p in logs],
                    "guides": [f"{p}:{f}" for p, f in guides],
                    "lives": [str(p) for p in lives],
                },
            ),
            out,
        )
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--log", type=Path, nargs="*", default=[], help="logs with ground_truth"
    )
    ap.add_argument(
        "--guide",
        nargs="*",
        default=[],
        help="guidance logs as EVENTS.jsonl:START_FLOOR",
    )
    ap.add_argument(
        "--live", type=Path, nargs="*", default=[], help="live-*.json reports"
    )
    ap.add_argument("--exp-id", default=None, help="writes run.json (E-<step>-<nn>)")
    ap.add_argument(
        "--guide-bundle", type=Path, default=None, help="the guidance logs' map"
    )
    a = ap.parse_args(argv)
    guides = [(Path(g.rsplit(":", 1)[0]), int(g.rsplit(":", 1)[1])) for g in a.guide]
    doc = run(
        a.bundle,
        a.out,
        IntegrityConfig(),
        a.log,
        guides,
        a.live,
        a.exp_id,
        guide_bundle=a.guide_bundle,
    )
    print(json.dumps(doc["pooled"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
