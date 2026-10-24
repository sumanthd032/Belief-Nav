"""Capture sessions with server fixes through the phone's belief engine
(S10.2; the T7 and T8 field tests of docs/17).

Events come from a recorded session and its ``session_fixes`` rows: ARCore
poses at ``pose_period_s`` with every tracking change, and the server's
answer after its own latency plus ``network_s``. By default the loop is
closed: at each recorded query frame the replay runner's copy of the phone's
``QueryScheduler`` decides, from the belief's committed state, whether the
phone would have sent it (every 1.5 s while not committed, every 8 s or 6 m
while committed); ``--open-loop`` sends every recorded query. The reference
is the same as in ``session_fixes`` (map truth where it exists, else the
ARCore window fit), given to the scorer as ``GroundTruth`` with the floor of
the fix rows.

T7 (phone down): for each raise time given, the delay to the first
committed tick after it and whether any committed tick in the following
``t7_window_s`` misleads (wrong floor, or more than the alert limit away).

Run from ``server/``:
    uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.session_replay --bundle MAP/bundle \\
        --fixes FIXES_DIR --out DIR [--raise SESSION_ID:T_S ...] SESSION_DIR...
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict
from pathlib import Path
from uuid import UUID

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import Config
from beliefnav_core.schemas import SCHEMA_VERSION, api
from beliefnav_core.schemas import eventlog as ev
from beliefnav_eval import runs
from beliefnav_eval.session_fixes import load_session

# docs/10 P4.2: no visible jump of the drawn content over this per frame.
P42_JUMP_M = 0.3


class SessionReplayConfig(Config):
    pose_period_s: float = 0.1
    # Wi-Fi round trip on top of the server's own time (campus p50, P3.6).
    network_s: float = 0.02
    # A tick is scored only while its reference is this recent (references
    # exist at answered queries, about every 1.5 s).
    truth_max_age_s: float = 2.0
    t7_window_s: float = 10.0
    t7_commit_within_s: float = 5.0


def events_of(
    sdir: Path, rows: list[dict], map_version: str, cfg: SessionReplayConfig
) -> tuple[list, list[tuple[int, float, object, object]]]:
    """The session's events without queries, and per query (time order) its
    time, the ARCore path walked by then, the request and the answer."""
    meta, frames, _ = load_session(sdir)
    t0 = frames[0]["t_ns"]
    out: list[tuple[int, int, object]] = []
    items: list[tuple[int, float, object, object]] = []
    seq = iter(range(10**9))

    def add(e):
        out.append((e.t_ns, next(seq), e))

    add(
        ev.SessionStart(
            t_ns=t0,
            schema_version=SCHEMA_VERSION,
            session_id=meta["session_id"],
            mode=ev.SessionMode.STUDY,
            device=meta["device"]["model"],
            app_version="session-replay",
            map_version=map_version,
        )
    )
    queries = {r["t_ns"] for r in rows}
    period = round(cfg.pose_period_s * 1e9)
    last_t, state = None, None
    walked, prev, walked_at = 0.0, None, {}
    for f in frames:
        t, tr = int(f["t_ns"]), f["tracking"]
        if tr == "TRACKING":
            c = np.asarray(f["T_A_Cgl"]).reshape(4, 4)[:3, 3]
            if prev is not None:
                walked += float(np.linalg.norm(c - prev))
            prev = c
        else:
            prev = None
        walked_at[t] = walked
        if tr != state:
            add(ev.TrackingChange(t_ns=t, state=tr))
            state = tr
        if t in queries or last_t is None or t - last_t >= period:
            add(ev.ArPose(t_ns=t, T_A_Cgl=f["T_A_Cgl"], tracking=tr))
            last_t = t
    for k, r in enumerate(rows):
        t = int(r["t_ns"])
        ref = r.get("truth_T_M_Ccv") or r.get("window_ref")
        if ref is not None:
            t_a = fr.cv_from_gl(np.asarray(r["T_A_Cgl"]).reshape(4, 4))
            add(
                ev.GroundTruth(
                    t_ns=t,
                    source=ev.TruthSource.SURVEYED,
                    floor=int(r["floor_from_height"]),
                    T_M_A=fr.to_row_major(np.asarray(ref) @ fr.se3_inverse(t_a)),
                )
            )
        rid = UUID(int=k + 1)
        sent = ev.LocalizeSent(
            t_ns=t,
            request_id=rid,
            priority=api.Priority.NORMAL,
            frame_t_ns=t,
            T_A_Cgl=r["T_A_Cgl"],
        )
        resp = api.LocalizeResponse.model_validate(
            {**r["response"], "request_id": str(rid), "map_version": map_version}
        )
        lat = resp.latency_ms.total / 1000.0 + cfg.network_s
        result = ev.LocalizeResult(
            t_ns=t + round(lat * 1e9),
            request_id=rid,
            http_status=200,
            rtt_ms=lat * 1000.0,
            response=resp,
        )
        items.append((t, walked_at.get(t, walked), sent, result))
    add(ev.SessionEnd(t_ns=int(frames[-1]["t_ns"]) + 1, reason="replay"))
    return [e for *_, e in sorted(out, key=lambda x: (x[0], x[1]))], items


def run_closed_loop(
    eng,
    base: list,
    items: list,
    sid: str,
    truth_max_age_s: float | None = None,
    fed: list | None = None,
) -> tuple:
    """Feeds the session in time order; at each recorded query the runner's
    scheduler decides whether it is sent. Returns the scored result and the
    number of queries sent; ``fed`` collects the events as fed, truth
    included, so the run can be replayed open loop (``integrity --log``)."""
    import heapq

    scorer = runs.Scorer(sid, truth_max_age_s)
    pending: list[tuple[int, int, object]] = []
    seq = iter(range(10**9))
    q = 0
    sent_n = 0

    def feed(e):
        if fed is not None:
            fed.append(e)
        scorer.observe(e)
        if not isinstance(e, ev.GroundTruth):
            scorer.outputs(eng.feed(e))

    for e in base:
        while True:
            next_q = items[q][0] if q < len(items) else None
            next_r = pending[0][0] if pending else None
            ts = [x for x in (next_q, next_r) if x is not None and x <= e.t_ns]
            if not ts:
                break
            if next_r is not None and next_r == min(ts):
                feed(heapq.heappop(pending)[2])
                continue
            t, walked, sent, result = items[q]
            q += 1
            if eng.query_due(t, walked, in_flight=len(pending)) is not None:
                feed(sent)
                heapq.heappush(pending, (result.t_ns, next(seq), result))
                sent_n += 1
        feed(e)
    return scorer.result, sent_n, scorer.decisions


def t7(ticks: list[runs.Tick], raise_s: float, cfg: SessionReplayConfig) -> dict:
    after = [t for t in ticks if raise_s <= t.t_s <= raise_s + cfg.t7_window_s]
    first = next((t for t in after if t.committed), None)
    delay = None if first is None else first.t_s - raise_s
    return {
        "raise_s": raise_s,
        "commit_delay_s": delay,
        "commit_ok": delay is not None and delay <= cfg.t7_commit_within_s,
        "committed_misleading": sum(1 for t in after if t.committed and not t.correct),
    }


def summarize(res: runs.SessionResult) -> dict:
    ticks = res.ticks
    with_best = [t for t in ticks if t.best_floor is not None]
    committed = [t for t in ticks if t.committed]
    errs = [t.error_m for t in committed if math.isfinite(t.error_m)]
    drawn = [t.render_error_m for t in committed if t.render_error_m is not None]
    steps = [t.render_step_m for t in committed if t.render_step_m is not None]
    return {
        "drawn_error_median_m": float(np.median(drawn)) if drawn else None,
        "drawn_error_p90_m": float(np.percentile(drawn, 90)) if drawn else None,
        "drawn_step_max_m": float(max(steps)) if steps else None,
        "drawn_jumps": sum(1 for x in steps if x > P42_JUMP_M),
        "drawn_jump_times_s": [
            round(t.t_s, 1)
            for t in committed
            if t.render_step_m is not None and t.render_step_m > P42_JUMP_M
        ],
        "ticks": len(ticks),
        "ticks_with_belief": len(with_best),
        "wrong_floor_ticks": sum(1 for t in with_best if not t.floor_correct),
        "committed_ticks": len(committed),
        "committed_misleading": sum(1 for t in committed if not t.correct),
        "committed_error_median_m": float(np.median(errs)) if errs else None,
        "committed_error_p90_m": float(np.percentile(errs, 90)) if errs else None,
    }


def run(
    sessions: list[Path],
    fixes_dir: Path,
    bundle: Path,
    out: Path,
    raises: dict[str, list[float]],
    cfg: SessionReplayConfig,
    exp_id: str | None = None,
    open_loop: bool = False,
) -> dict:
    from beliefnav_eval.engine import Engine

    rows = [
        json.loads(line)
        for line in (fixes_dir / "fixes.jsonl").read_text().splitlines()
        if line.strip()
    ]
    truth_dir = fixes_dir / "truth"
    truth = {}
    if (truth_dir / "gt.jsonl").exists():
        for line in (truth_dir / "gt.jsonl").read_text().splitlines():
            if line.strip():
                g = json.loads(line)
                truth[(g["session"], int(g["t_ns"]))] = (
                    np.asarray(g["T_M_Ccv"]).reshape(4, 4).tolist()
                )
    map_version = json.loads((bundle / "manifest.json").read_text())["map_version"]
    out.mkdir(parents=True, exist_ok=True)
    doc: dict = {
        "config": cfg.model_dump(),
        "bundle": str(bundle),
        "loop": "open" if open_loop else "closed",
        "sessions": {},
    }
    for sdir in sessions:
        sid = json.loads((sdir / "session.json").read_text())["session_id"]
        rs = sorted((r for r in rows if r["session"] == sid), key=lambda r: r["t_ns"])
        for r in rs:
            r["truth_T_M_Ccv"] = truth.get((sid, int(r["t_ns"])))
        base, items = events_of(sdir, rs, map_version, cfg)
        fed: list = []
        with Engine(bundle, prompts=False) as eng:
            if open_loop:
                events = sorted(
                    base + [x for _, _, a, b in items for x in (a, b)],
                    key=lambda e: e.t_ns,
                )
                scorer = runs.Scorer(sid, cfg.truth_max_age_s)
                for e in events:
                    scorer.observe(e)
                    if not isinstance(e, ev.GroundTruth):
                        scorer.outputs(eng.feed(e))
                res, sent_n, decisions = scorer.result, len(items), scorer.decisions
                fed = events
            else:
                res, sent_n, decisions = run_closed_loop(
                    eng, base, items, sid, cfg.truth_max_age_s, fed
                )
        (out / f"{sid}.events.jsonl").write_text(
            "".join(e.model_dump_json(exclude_none=True) + "\n" for e in fed)
        )
        (out / f"{sid}.decisions.jsonl").write_text(
            "".join(d.model_dump_json(exclude_none=True) + "\n" for d in decisions)
        )
        (out / f"{sid}.ticks.jsonl").write_text(
            "".join(json.dumps(asdict(t)) + "\n" for t in res.ticks)
        )
        s = {"queries_recorded": len(items), "queries_sent": sent_n, **summarize(res)}
        s["t7"] = [t7(res.ticks, x, cfg) for x in raises.get(sid, [])]
        doc["sessions"][sid] = s
        print(sid, json.dumps(s))
    (out / "report.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.config import BeliefConfig
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                exp_id,
                {"session_replay": cfg, "belief": BeliefConfig()},
                extra={
                    "bundle": str(bundle),
                    "fixes": str(fixes_dir),
                    "sessions": [str(x) for x in sessions],
                    "raises": raises,
                    "loop": doc["loop"],
                },
            ),
            out,
        )
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--fixes", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--raise",
        dest="raises",
        action="append",
        default=[],
        help="SESSION_ID:SECONDS, a moment the phone was raised (T7)",
    )
    ap.add_argument("--exp-id", default=None, help="writes run.json (E-<step>-<nn>)")
    ap.add_argument("--open-loop", action="store_true", help="send every query")
    ap.add_argument("sessions", type=Path, nargs="+")
    a = ap.parse_args(argv)
    raises: dict[str, list[float]] = {}
    for x in a.raises:
        sid, t = x.rsplit(":", 1)
        raises.setdefault(sid, []).append(float(t))
    run(
        a.sessions,
        a.fixes,
        a.bundle,
        a.out,
        raises,
        SessionReplayConfig(),
        a.exp_id,
        a.open_loop,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
