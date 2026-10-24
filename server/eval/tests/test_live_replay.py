import uuid

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.schemas import eventlog as ev
from beliefnav_eval.live_replay import LiveReplayConfig, events_of, spans


def cam(x, y):
    t = np.eye(4)
    t[:3, 3] = [x, y, 0.0]
    return t


def record(k, y, floor=None, p=0.9, status=500):
    t_a_cgl = fr.gl_from_cv(cam(1.0 * k, y))
    meta = {
        "map_version": "b_v1-aaaa",
        "device_id": "d",
        "request_id": str(uuid.UUID(int=k + 1)),
        "priority": "NORMAL",
        "t_ns": 10**9 + k * 1_500_000_000,
        "intrinsics": {"fx": 1, "fy": 1, "cx": 0, "cy": 0, "w": 640, "h": 360},
        "T_A_Cgl": fr.to_row_major(t_a_cgl),
        "gravity_Cgl": [0.0, -1.0, 0.0],
    }
    if floor is None:
        return {"meta": meta, "outcome": "rejected", "status": status, "rtt_ms": 50.0}
    h = {
        "T_M_Ccv": fr.to_row_major(cam(1.0 * k, y + (floor - 5) * 3.69)),
        "cov6": [0.0] * 36,
        "floor": floor,
        "place_node": "n",
        "inliers": 100,
        "inlier_ratio": 0.9,
        "retrieval_sim": 0.6,
        "alias_margin": 0.3,
        "reproj_px": 1.0,
        "p_correct": p,
    }
    resp = {
        "request_id": meta["request_id"],
        "map_version": "b_v1-aaaa",
        "latency_ms": {"retrieval": 1, "matching": 1, "pnp": 1, "total": 3},
        "hypotheses": [h],
    }
    return {
        "meta": meta,
        "outcome": "answer",
        "status": 200,
        "rtt_ms": 200.0,
        "encode_ms": 10.0,
        "response": resp,
    }


def test_events_carry_answers_errors_and_floor_from_height():
    recs = [record(k, 1.4, 5) for k in range(8)]
    recs[3] = record(3, 1.4)  # an HTTP 500
    recs += [record(8 + k, 1.4 + 3.69, 6) for k in range(8)]
    recs[12] = record(12, 1.4 + 3.69, 5, p=0.95)  # the stacked look-alike
    rep = {
        "created_utc": "2026-10-24T07:48:04Z",
        "device": {"model": "SM-A566E"},
        "map": {"map_version": "b_v1-aaaa"},
        "records": recs,
    }
    events, rows = events_of(rep, LiveReplayConfig())
    assert isinstance(events[0], ev.SessionStart)
    assert isinstance(events[-1], ev.SessionEnd)
    assert [e.t_ns for e in events] == sorted(e.t_ns for e in events)
    results = [e for e in events if isinstance(e, ev.LocalizeResult)]
    assert len(results) == 16
    assert results[3].http_status == 500 and results[3].response is None
    assert results[0].t_ns == recs[0]["meta"]["t_ns"] + 210_000_000
    assert [r["floor_from_height"] for r in rows] == [5] * 8 + [6] * 8
    wrong = [r for r in rows if r["top_floor"] not in (None, r["floor_from_height"])]
    assert [r["t_s"] for r in wrong] == [12 * 1.5]
    truth = [e for e in events if isinstance(e, ev.GroundTruth)]
    assert truth and {e.floor for e in truth} == {5, 6}


def test_spans_join_close_times():
    assert spans([1.0, 2.0, 4.0, 10.0]) == [[1.0, 4.0], [10.0, 10.0]]
