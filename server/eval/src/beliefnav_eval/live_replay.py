"""Live localization reports through the phone's belief engine (S10.2).

The Developer screen "Live localization (S10.1)" saves every query it sent
with its ARCore pose and the server's answer (``live-*.json``). This turns a
report into a replay event log, the phone's real answers at the time they
arrived, and runs the Kotlin engine on it with the published bundle
(D-0023: Python only feeds events and reads the trace).

The reports keep no images, so the reference is weaker than a map truth:
the floor comes from the ARCore height (the start floor plus whole storeys,
reliable on stairs, not in a lift, E-10-02), and ``T_M_A`` from a heading and
offset fitted to the right-floor top answers within a window of path
(``session_fixes.reference_poses``). The scorer counts a tick on the wrong
floor when its camera is at least half a storey off in height
(``runs.WRONG_FLOOR_M``), so the floor labels on a flight do not matter.

Run from ``server/``:
    uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.live_replay --bundle MAP_DIR/bundle \\
        --out DIR REPORT.json...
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
from beliefnav_eval.session_fixes import (
    SessionFixesConfig,
    height_floors,
    reference_poses,
)


class LiveReplayConfig(Config):
    start_floor: int = 5
    storey_m: float = 3.69  # floor 5 to 6 in map v3 (frame.json)
    # Answers below this p_correct do not shape the reference fit.
    reference_min_p: float = 0.5


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def events_of(rep: dict, cfg: LiveReplayConfig) -> tuple[list, list[dict]]:
    """The event log of one report, and per record its time, ARCore height
    floor and top answer (for the summary)."""
    recs = sorted(rep["records"], key=lambda r: r["meta"]["t_ns"])
    t0 = recs[0]["meta"]["t_ns"]
    t_a = [fr.from_row_major(r["meta"]["T_A_Cgl"]) for r in recs]
    ys = np.array([t[1, 3] for t in t_a])
    floors = height_floors(ys, float(ys[0]), cfg.start_floor, cfg.storey_m)

    tops = []
    for r, f in zip(recs, floors, strict=True):
        hs = (r.get("response") or {}).get("hypotheses") or []
        h = hs[0] if hs else None
        ok = h is not None and h["floor"] == f and h["p_correct"] >= cfg.reference_min_p
        tops.append(fr.from_row_major(h["T_M_Ccv"])[:3, 3] if ok else None)
    t_a_cv = [fr.cv_from_gl(t) for t in t_a]
    refs = reference_poses(t_a_cv, tops, SessionFixesConfig())

    out: list[tuple[int, int, object]] = []
    seq = iter(range(10**9))

    def add(e):
        out.append((e.t_ns, next(seq), e))

    add(
        ev.SessionStart(
            t_ns=t0,
            schema_version=SCHEMA_VERSION,
            session_id=f"live-{rep['created_utc'].replace(':', '').replace('-', '')}",
            mode=ev.SessionMode.STUDY,
            device=rep["device"]["model"],
            app_version="live-report",
            map_version=rep["map"]["map_version"],
        )
    )
    rows = []
    for k, (r, f, ref) in enumerate(zip(recs, floors, refs, strict=True)):
        m = r["meta"]
        t = int(m["t_ns"])
        if ref is not None:
            add(
                ev.GroundTruth(
                    t_ns=t,
                    source=ev.TruthSource.SURVEYED,
                    floor=int(f),
                    T_M_A=fr.to_row_major(ref @ fr.se3_inverse(t_a_cv[k])),
                )
            )
        add(ev.ArPose(t_ns=t, T_A_Cgl=m["T_A_Cgl"], tracking="TRACKING"))
        rid = UUID(m["request_id"])
        add(
            ev.LocalizeSent(
                t_ns=t,
                request_id=rid,
                priority=m["priority"],
                frame_t_ns=t,
                T_A_Cgl=m["T_A_Cgl"],
            )
        )
        rtt = float(r.get("rtt_ms") or 0.0)
        arrive = t + round((float(r.get("encode_ms") or 0.0) + rtt) * 1e6)
        resp = r.get("response")
        add(
            ev.LocalizeResult(
                t_ns=arrive,
                request_id=rid,
                http_status=int(r.get("status") or 0),
                rtt_ms=rtt,
                response=api.LocalizeResponse.model_validate(resp) if resp else None,
                error=None if resp else str(r["outcome"]),
            )
        )
        hs = (resp or {}).get("hypotheses") or []
        rows.append(
            {
                "t_s": (t - t0) * 1e-9,
                "dy_m": float(ys[k] - ys[0]),
                "floor_from_height": int(f),
                "outcome": r["outcome"],
                "top_floor": hs[0]["floor"] if hs else None,
                "top_p": hs[0]["p_correct"] if hs else None,
            }
        )
    end = max(e[0] for e in out) + 1
    add(ev.SessionEnd(t_ns=end, reason="replay"))
    return [e for *_, e in sorted(out, key=lambda x: (x[0], x[1]))], rows


def summarize(res: runs.SessionResult, rows: list[dict], prior: float) -> dict:
    ticks = res.ticks
    answered = [r for r in rows if r["top_floor"] is not None]
    wrong = [r for r in answered if r["top_floor"] != r["floor_from_height"]]
    with_best = [t for t in ticks if t.best_floor is not None]
    wrong_ticks = [t for t in with_best if not t.floor_correct]
    committed = [t for t in ticks if t.committed]
    return {
        "queries": len(rows),
        "answered": len(answered),
        "answers_wrong_floor": len(wrong),
        "answers_wrong_floor_confident": sum(1 for r in wrong if r["top_p"] >= prior),
        "ticks": len(ticks),
        "ticks_with_belief": len(with_best),
        "belief_wrong_floor_ticks": len(wrong_ticks),
        "belief_wrong_floor_share": (
            len(wrong_ticks) / len(with_best) if with_best else None
        ),
        "belief_wrong_floor_spans_s": spans([t.t_s for t in wrong_ticks]),
        "committed_ticks": len(committed),
        "committed_wrong_floor": sum(1 for t in committed if not t.floor_correct),
        "committed_misleading": sum(1 for t in committed if not t.correct),
        "median_error_m": (
            float(np.median([t.error_m for t in with_best if math.isfinite(t.error_m)]))
            if with_best
            else None
        ),
    }


def spans(ts: list[float], gap_s: float = 2.5) -> list[list[float]]:
    out: list[list[float]] = []
    for t in sorted(ts):
        if out and t - out[-1][1] <= gap_s:
            out[-1][1] = t
        else:
            out.append([t, t])
    return [[round(a, 1), round(b, 1)] for a, b in out]


def run(
    reports: list[Path],
    bundle: Path,
    out: Path,
    cfg: LiveReplayConfig,
    exp_id: str | None = None,
) -> dict:
    from beliefnav_eval.engine import Engine

    out.mkdir(parents=True, exist_ok=True)
    doc: dict = {"config": cfg.model_dump(), "bundle": str(bundle), "reports": {}}
    for path in reports:
        rep = load(path)
        events, rows = events_of(rep, cfg)
        prior = next(
            (
                r["response"]["calibrator"]["prior_correct"]
                for r in rep["records"]
                if (r.get("response") or {}).get("calibrator")
            ),
            0.5,
        )
        name = path.stem
        (out / f"{name}.events.jsonl").write_text(
            "".join(e.model_dump_json(exclude_none=True) + "\n" for e in events)
        )
        with Engine(bundle, prompts=False) as eng:
            res = runs.run_open_loop(eng, events, name)
        (out / f"{name}.ticks.jsonl").write_text(
            "".join(json.dumps(asdict(t)) + "\n" for t in res.ticks)
        )
        (out / f"{name}.queries.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows)
        )
        doc["reports"][name] = summarize(res, rows, prior)
        print(name, json.dumps(doc["reports"][name]))
    (out / "report.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.config import BeliefConfig
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                exp_id,
                {"live_replay": cfg, "belief": BeliefConfig()},
                extra={"bundle": str(bundle), "reports": [str(r) for r in reports]},
            ),
            out,
        )
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None, help="writes run.json (E-<step>-<nn>)")
    ap.add_argument("reports", type=Path, nargs="+")
    a = ap.parse_args(argv)
    run(a.reports, a.bundle, a.out, LiveReplayConfig(), a.exp_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
