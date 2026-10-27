import itertools
import json
import uuid
from pathlib import Path

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.schemas import api
from beliefnav_core.schemas import eventlog as ev
from beliefnav_eval import engine, runs
from beliefnav_eval.integrity import (
    IntegrityConfig,
    guide_events,
    pooled,
    read_guide,
    run,
    score,
    wilson,
)

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
S = 1_000_000_000


def cam(x, y):
    t = np.eye(4)
    t[:3, 3] = [x, y, 0.0]
    return t


def guide_log(n=8, answer_floor=5):
    """A guidance log walking along x at one height.

    Every query is answered on ``answer_floor``.
    """
    out = [
        ev.SessionStart(
            t_ns=S,
            schema_version="1.1.0",
            session_id="guide-test",
            mode=ev.SessionMode.USER,
            device="d",
            app_version="0",
            map_version="b_v1-aaaa",
        )
    ]
    for k in range(n):
        t = S + k * 1_500_000_000
        pose = fr.to_row_major(fr.gl_from_cv(cam(1.0 * k, 1.4)))
        rid = uuid.UUID(int=k + 1)
        out.append(ev.ArPose(t_ns=t, T_A_Cgl=pose, tracking="TRACKING"))
        out.append(
            ev.LocalizeSent(
                t_ns=t, request_id=rid, priority="NORMAL", frame_t_ns=t, T_A_Cgl=pose
            )
        )
        h = api.LocalizeHypothesis(
            T_M_Ccv=fr.to_row_major(
                cam(1.0 * k + 10.0, 1.4 + (answer_floor - 5) * 3.69)
            ),
            cov6=[0.0] * 36,
            floor=answer_floor,
            place_node="n",
            inliers=100,
            inlier_ratio=0.9,
            retrieval_sim=0.6,
            alias_margin=0.3,
            reproj_px=1.0,
            p_correct=0.9,
        )
        out.append(
            ev.LocalizeResult(
                t_ns=t + 300_000_000,
                request_id=rid,
                http_status=200,
                rtt_ms=300.0,
                response=api.LocalizeResponse(
                    request_id=rid,
                    map_version="b_v1-aaaa",
                    latency_ms=api.LocalizeLatency(
                        retrieval=1, matching=1, pnp=1, total=3
                    ),
                    hypotheses=[h],
                ),
            )
        )
    return out


def test_wilson_interval():
    assert wilson(0, 0, 1.96) is None
    lo, hi = wilson(0, 50, 1.96)
    assert lo == 0.0 and 0.06 < hi < 0.08
    lo, hi = wilson(5, 10, 1.96)
    assert lo < 0.5 < hi


def test_guidance_logs_get_truth_from_height_and_right_floor_answers():
    events = guide_events(guide_log(), 5, IntegrityConfig())
    truth = [e for e in events if isinstance(e, ev.GroundTruth)]
    assert len(truth) == 8
    assert all(g.floor == 5 for g in truth)
    # The reference moves the ARCore track 10 m along x, as the answers say.
    t_m_a = fr.from_row_major(truth[4].T_M_A)
    assert abs(t_m_a[0, 3] - 10.0) < 1e-6
    # Each truth comes just before the event at its time, and times never decrease.
    assert all(a.t_ns <= b.t_ns for a, b in itertools.pairwise(events))
    k = events.index(truth[0])
    assert isinstance(events[k + 1], ev.ArPose)

    # Answers on the floor above disagree with the height floor: no truth.
    assert not any(
        isinstance(e, ev.GroundTruth)
        for e in guide_events(guide_log(answer_floor=6), 5, IntegrityConfig())
    )


def tick(committed, floor_ok=True, err=0.5, pl=1.0):
    return runs.Tick(
        t_s=0.0,
        committed=committed,
        wmax=1.0,
        entropy=0.0,
        best_floor=5,
        true_floor=5,
        error_m=err,
        action="GUIDE",
        state="COMMITTED",
        vertical_error_m=0.0 if floor_ok else 3.6,
        pl_m=pl,
    )


def test_score_splits_wrong_floor_and_wrong_place_per_tick_and_episode():
    res = runs.SessionResult(
        "s",
        [
            tick(True),
            tick(True, err=3.0),  # wrong place, hazardous (pl within the alert limit)
            tick(False),
            tick(True, floor_ok=False),  # wrong floor
            tick(True, err=0.4, pl=0.3),  # misleading but within the alert limit
        ],
    )
    s = score(res, IntegrityConfig())
    assert (s["committed_ticks"], s["wrong_floor_ticks"], s["wrong_place_ticks"]) == (
        4,
        1,
        1,
    )
    assert (s["episodes"], s["wrong_floor_episodes"], s["wrong_place_episodes"]) == (
        2,
        1,
        1,
    )
    assert s["misleading_ticks"] == 3
    assert s["hazardous_ticks"] == 2
    p = pooled({"s": s}, IntegrityConfig())
    assert p["availability"] == 0.8
    assert p["wrong_floor_episode_rate"] == 0.5


@pytest.mark.skipif(not engine.available(), reason="replay runner not built")
def test_simulated_logs_run_through_the_engine(tmp_path):
    log = FIXTURES / "eventlogs" / "pj_worst_lift.jsonl"
    doc = run(
        FIXTURES / "buildings" / "pj_sim_worst", tmp_path, IntegrityConfig(), logs=[log]
    )
    p = doc["pooled"]
    assert p["committed_ticks"] > 0
    # The committed golden trace of this log has no wrong-floor commitment.
    assert p["wrong_floor_ticks"] == 0
    assert (tmp_path / "stanford.png").exists()
    assert json.loads((tmp_path / "stanford.json").read_text())


def test_read_guide_fills_empty_device_and_version_from_the_summary(tmp_path):
    start = {
        "type": "session_start",
        "t_ns": 1,
        "schema_version": "1.1.0",
        "session_id": "guide-x",
        "mode": "USER",
        "device": "",
        "app_version": "",
        "config_hashes": {},
    }
    log = tmp_path / "guide-A-1-events.jsonl"
    log.write_text(json.dumps(start) + "\n")
    with pytest.raises(ValueError):
        ev.parse_event(json.dumps(start))
    summary = {"device": "SM-A566E", "app_version": "0.1.0"}
    (tmp_path / "guide-A-1-summary.json").write_text(json.dumps(summary))
    events = read_guide(log)
    assert (events[0].device, events[0].app_version) == ("SM-A566E", "0.1.0")
