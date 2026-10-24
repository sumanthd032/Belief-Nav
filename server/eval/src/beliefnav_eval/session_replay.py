"""Capture sessions with server fixes through the phone's belief engine
(S10.2; the T7 and T8 field tests of docs/17).

Events come from a recorded session and its ``session_fixes`` rows: ARCore
poses at ``pose_period_s`` with every tracking change, one request per
query frame, and the server's answer after its own latency plus
``network_s``. The reference is the same as in ``session_fixes`` (map truth
where it exists, else the ARCore window fit), given to the scorer as
``GroundTruth`` with the floor from the ARCore height.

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


class SessionReplayConfig(Config):
    pose_period_s: float = 0.1
    # Wi-Fi round trip on top of the server's own time (campus p50, P3.6).
    network_s: float = 0.02
    t7_window_s: float = 10.0
    t7_commit_within_s: float = 5.0


def events_of(
    sdir: Path, rows: list[dict], map_version: str, cfg: SessionReplayConfig
) -> list:
    meta, frames, _ = load_session(sdir)
    t0 = frames[0]["t_ns"]
    out: list[tuple[int, int, object]] = []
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
    for f in frames:
        t, tr = int(f["t_ns"]), f["tracking"]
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
        add(
            ev.LocalizeSent(
                t_ns=t,
                request_id=rid,
                priority=api.Priority.NORMAL,
                frame_t_ns=t,
                T_A_Cgl=r["T_A_Cgl"],
            )
        )
        resp = api.LocalizeResponse.model_validate(
            {**r["response"], "request_id": str(rid), "map_version": map_version}
        )
        lat = resp.latency_ms.total / 1000.0 + cfg.network_s
        add(
            ev.LocalizeResult(
                t_ns=t + round(lat * 1e9),
                request_id=rid,
                http_status=200,
                rtt_ms=lat * 1000.0,
                response=resp,
            )
        )
    add(ev.SessionEnd(t_ns=int(frames[-1]["t_ns"]) + 1, reason="replay"))
    return [e for *_, e in sorted(out, key=lambda x: (x[0], x[1]))]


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
    return {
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
    doc: dict = {"config": cfg.model_dump(), "bundle": str(bundle), "sessions": {}}
    for sdir in sessions:
        sid = json.loads((sdir / "session.json").read_text())["session_id"]
        rs = sorted((r for r in rows if r["session"] == sid), key=lambda r: r["t_ns"])
        for r in rs:
            r["truth_T_M_Ccv"] = truth.get((sid, int(r["t_ns"])))
        events = events_of(sdir, rs, map_version, cfg)
        (out / f"{sid}.events.jsonl").write_text(
            "".join(e.model_dump_json(exclude_none=True) + "\n" for e in events)
        )
        with Engine(bundle, prompts=False) as eng:
            res = runs.run_open_loop(eng, events, sid)
        (out / f"{sid}.ticks.jsonl").write_text(
            "".join(json.dumps(asdict(t)) + "\n" for t in res.ticks)
        )
        s = summarize(res)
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
    ap.add_argument("sessions", type=Path, nargs="+")
    a = ap.parse_args(argv)
    raises: dict[str, list[float]] = {}
    for x in a.raises:
        sid, t = x.rsplit(":", 1)
        raises.setdefault(sid, []).append(float(t))
    run(a.sessions, a.fixes, a.bundle, a.out, raises, SessionReplayConfig(), a.exp_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
