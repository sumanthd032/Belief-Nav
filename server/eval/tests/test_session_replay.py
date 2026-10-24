import json

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.schemas import eventlog as ev
from beliefnav_eval.runs import Tick
from beliefnav_eval.session_replay import SessionReplayConfig, events_of, t7


def test_events_follow_tracking_and_answer_after_the_server_time(tmp_path):
    t_a = fr.gl_from_cv(fr.se3(np.eye(3), [0.0, 1.4, 0.0])).reshape(-1).tolist()
    frames = [
        {"t_ns": k * 33_000_000, "T_A_Cgl": t_a, "tracking": tr, "image": None}
        for k, tr in enumerate(["TRACKING"] * 10 + ["PAUSED"] * 5 + ["TRACKING"] * 10)
    ]
    (tmp_path / "frames.jsonl").write_text(
        "".join(json.dumps(f) + "\n" for f in frames)
    )
    (tmp_path / "session.json").write_text(
        json.dumps({"session_id": "s", "device": {"model": "m"}, "start_floor": 5})
    )
    resp = {
        "request_id": "00000000-0000-0000-0000-000000000009",
        "map_version": "x_v1-aaaa",
        "latency_ms": {"retrieval": 1, "matching": 1, "pnp": 1, "total": 100},
        "hypotheses": [],
        "reason": "NO_OVERLAP",
    }
    rows = [
        {
            "t_ns": 66_000_000,
            "T_A_Cgl": t_a,
            "floor_from_height": 5,
            "window_ref": np.eye(4).tolist(),
            "response": resp,
        }
    ]
    cfg = SessionReplayConfig()
    events, items = events_of(tmp_path, rows, "b_v1-aaaa", cfg)
    kinds = [type(e).__name__ for e in events]
    assert kinds[0] == "SessionStart" and kinds[-1] == "SessionEnd"
    changes = [e.state for e in events if isinstance(e, ev.TrackingChange)]
    assert [str(c) for c in changes] == ["TRACKING", "PAUSED", "TRACKING"]
    assert any(isinstance(e, ev.GroundTruth) for e in events)
    assert not any(isinstance(e, ev.LocalizeResult) for e in events)
    ((t, walked, sent, res),) = items
    assert t == 66_000_000 and walked == 0.0
    assert isinstance(sent, ev.LocalizeSent) and sent.request_id == res.request_id
    assert res.t_ns == 66_000_000 + round((0.1 + cfg.network_s) * 1e9)
    assert res.response.map_version == "b_v1-aaaa"


def test_t7_measures_the_delay_to_commit_after_a_raise():
    def tick(t, committed, err=0.5):
        return Tick(t, committed, 1.0, 0.0, 5, 5, err, None, None)

    ticks = [
        tick(9.0, False),
        tick(10.5, False),
        tick(12.0, True),
        tick(13.0, True, 5.0),
    ]
    r = t7(ticks, 10.0, SessionReplayConfig())
    assert r["commit_delay_s"] == 2.0 and r["commit_ok"]
    assert r["committed_misleading"] == 1
