import math
from collections import Counter

import numpy as np
import pytest

from beliefnav_core import calibration as cal
from beliefnav_core import frames as fr
from beliefnav_core.schemas import eventlog as ev
from beliefnav_sim import fixes
from beliefnav_sim.session import SessionSim, SimConfig, make_scenario, simulate
from beliefnav_sim.world import World

WORLD = World.pj("worst")
CFG = SimConfig()


def _sessions(n, seed=11, policy="passive"):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        sc = make_scenario(WORLD, rng, CFG, i)
        sim = SessionSim(WORLD, sc, CFG, seed=seed * 1000 + i, policy=policy)
        events = sim.step()
        while not sim.done:
            events += sim.step()
        out.append((sim, events))
    return out


SESSIONS = _sessions(25)


def test_logs_are_valid_and_ordered():
    for _, events in SESSIONS:
        ev.check_events(events)
        assert isinstance(events[0], ev.SessionStart)
        assert isinstance(events[-1], ev.SessionEnd)
        for e in events:
            type(e).model_validate(e.model_dump())


def test_simulation_is_deterministic():
    rng = np.random.default_rng(3)
    sc = make_scenario(WORLD, rng, CFG, 0)
    a = simulate(WORLD, sc, CFG, seed=42)
    b = simulate(WORLD, sc, CFG, seed=42)
    assert [e.model_dump_json() for e in a] == [e.model_dump_json() for e in b]


def test_ar_poses_agree_with_ground_truth():
    """Truth T_{M<-A} applied to the logged AR pose puts the camera at eye
    height above the true floor (or between floors on a staircase)."""
    heights = []
    for _, events in SESSIONS[:10]:
        truth = None
        for e in events:
            if isinstance(e, ev.GroundTruth):
                truth = e
            elif isinstance(e, ev.ArPose) and truth and e.t_ns == truth.t_ns:
                cam = fr.compose(
                    fr.from_row_major(truth.T_M_A), fr.from_row_major(e.T_A_Cgl)
                )
                heights.append(cam[1, 3] - WORLD.floor_y[truth.floor])
    heights = np.array(heights)
    assert np.all(np.abs(heights - 1.4) < 1.9)
    assert np.mean((heights > 1.2) & (heights < 1.6)) > 0.9


def test_fixes_are_correct_or_other_floor_confusers():
    sim, events = SESSIONS[0]
    truth = None
    for e in events:
        if isinstance(e, ev.GroundTruth):
            truth = e
        if isinstance(e, ev.LocalizeResult) and e.response is not None and truth:
            labels = sim.fix_labels[str(e.request_id)]
            for hyp, correct in zip(e.response.hypotheses, labels, strict=True):
                if correct:
                    assert hyp.floor == truth.floor
                p = e.response.hypotheses
                assert [h.p_correct for h in p] == sorted(
                    (h.p_correct for h in p), reverse=True
                )


def test_best_fix_is_often_on_the_wrong_floor():
    """The worst case is strongly aliased: trusting the best fix is wrong a
    large share of the time (the condition C1 is about)."""
    wrong = total = 0
    for sim, events in SESSIONS:
        for e in events:
            if (
                isinstance(e, ev.LocalizeResult)
                and e.response
                and e.response.hypotheses
            ):
                total += 1
                wrong += not sim.fix_labels[str(e.request_id)][0]
    assert 0.15 < wrong / total < 0.6


def test_p_correct_is_calibrated_on_fresh_fixes():
    rng = np.random.default_rng(77)
    model = fixes.FixModelConfig()
    kinds = rng.choice([0, 1, 2], size=6000, p=[0.5, 0.35, 0.15])
    locs = rng.uniform(0.2, 0.95, 6000)
    p = [
        fixes.p_correct(model, fixes.features(k, loc, rng))
        for k, loc in zip(kinds, locs, strict=True)
    ]
    assert cal.ece(p, (kinds == 0).astype(float)) < 0.03


def test_ocr_confuses_the_floor_digit_at_the_set_rate():
    sim, _ = SESSIONS[0]
    reads = Counter(sim._read("CR 503") for _ in range(20_000))
    other = sum(n for text, n in reads.items() if text in ("CR 403", "CR 603"))
    assert other / 20_000 == pytest.approx(CFG.ocr_digit_confusion, abs=0.006)


def test_lift_rides_pause_tracking_and_report_motion():
    lift = [
        events
        for _, events in _sessions(30, seed=5)
        if any(
            isinstance(e, ev.MotionEvent) and e.kind is ev.MotionKind.LIFT
            for e in events
        )
    ]
    assert lift, "some step-free sessions take the lift"
    for events in lift:
        states = [e.state for e in events if isinstance(e, ev.TrackingChange)]
        assert ev.TrackingState.PAUSED in states and ev.TrackingState.TRACKING in states


def test_prompt_is_followed_in_closed_loop():
    rng = np.random.default_rng(8)
    sc = make_scenario(WORLD, rng, CFG, 0)
    cfg = SimConfig(prompt_compliance=1.0)
    sim = SessionSim(WORLD, sc, cfg, seed=8, policy="engine")
    for _ in range(5):
        sim.step()
    decision = ev.DecisionEvent(
        t_ns=sim._ns(),
        action=ev.DecisionAction.DISAMBIGUATE,
        state=ev.GuidanceState.PROMPTING,
        prompt=ev.PromptInfo(yaw_offset_deg=90.0, expected_ig_bits=0.5, cost_s=2.5),
    )
    heading_before = sim.camera_heading()
    sim.apply_decision(decision)
    events, turned = [], 0.0
    for _ in range(40):
        events += sim.step()
        turned = max(turned, abs(fr.wrap_angle(sim.camera_heading() - heading_before)))
    assert turned > math.radians(60)
    assert any(
        isinstance(e, ev.UserAction) and e.action is ev.UserActionKind.PROMPT_ALIGNED
        for e in events
    )
    assert any(
        isinstance(e, ev.LocalizeSent) and e.high_res and e.priority.value == "ACTIVE"
        for e in events
    )


def test_regression_logs_are_current():
    from beliefnav_sim import regression

    for name, text in regression.render().items():
        path = regression.default_dir() / name
        assert path.read_text(encoding="utf-8") == text, (
            f"{path} is stale: run `uv run python -m beliefnav_sim.regression`"
        )
