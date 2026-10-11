from datetime import datetime, timedelta

import numpy as np
import pytest

from beliefnav_core.calibration import reliability_curve
from beliefnav_need.availability import (
    DecayObservation,
    VerificationCache,
    availability,
    decayed,
    fit_half_life,
    renewal_half_life,
)
from beliefnav_sim import need_world as nw

T0 = datetime(2026, 10, 13, 10, 0, tzinfo=nw.IST)


def test_closed_or_timetabled_places_are_unavailable(world):
    copy = world.places["F4-O-COPY"].node
    assert availability(copy, world.timetables, T0, 0.95) == pytest.approx(0.9)
    assert availability(copy, world.timetables, T0.replace(hour=19), 0.95) == 0.0
    tid, tt = next(iter(world.timetables.items()))
    room = next(
        p.node for p in world.places.values() if p.node.knowledge.timetable_id == tid
    )
    slot = tt.slots[0]
    busy = datetime(2026, 10, 11 + slot.day, int(slot.start[:2]), 5, tzinfo=nw.IST)
    assert availability(room, world.timetables, busy, 0.95) == 0.0
    free = busy.replace(hour=18)
    assert availability(room, world.timetables, free, 0.95) == pytest.approx(0.95)


def test_decay_returns_to_the_prior():
    assert decayed(0.9, 0.0, 0.0, 2.0) == pytest.approx(0.0)
    assert decayed(0.9, 0.0, 2.0, 2.0) == pytest.approx(0.45)
    assert decayed(0.9, 0.0, 200.0, 2.0) == pytest.approx(0.9, abs=1e-9)


def test_cache_keeps_the_latest_outcome():
    c = VerificationCache(half_life_h=2.0)
    c.record("x", T0, 0.0)
    c.record("x", T0 - timedelta(hours=1), 1.0)
    assert c.adjust("x", 0.8, T0) == pytest.approx(0.0), "an older report is ignored"
    assert c.adjust("x", 0.8, T0 - timedelta(minutes=5)) == 0.8, "not yet reported"
    assert c.adjust("y", 0.8, T0) == 0.8
    c.clear()
    assert c.adjust("x", 0.8, T0) == 0.8


def observations(world, n, seed):
    rng = np.random.default_rng(seed)
    ids = [pid for pid in world.places if world.outages[pid]]
    out = []
    for _ in range(n):
        pid = ids[int(rng.integers(len(ids)))]
        t = nw.WEEK_START + timedelta(hours=float(rng.uniform(0, 160)))
        dt = float(rng.uniform(0, 8))
        out.append(
            DecayObservation(
                prior=world.prior(pid),
                observed=float(world.working(pid, t)),
                hours=dt,
                working_later=world.working(pid, t + timedelta(hours=dt)),
            )
        )
    return out


def test_half_life_fit_recovers_the_simulated_outages(world):
    fitted = fit_half_life(observations(world, 6000, seed=1))
    truth = renewal_half_life(0.95, world.cfg.outage_mean_h)
    assert 0.6 * truth < fitted < 1.6 * truth
    held = observations(world, 4000, seed=2)
    p = [decayed(o.prior, o.observed, o.hours, fitted) for o in held]
    y = [float(o.working_later) for o in held]
    assert reliability_curve(np.array(p), np.array(y)).ece < 0.05


def test_pipeline_uses_the_cache(pipe):
    i = next(k for k, c in enumerate(pipe.cards) if c.id == "F4-O-COPY")
    before = pipe.availability([i], T0)[0]
    pipe.cache.record("F4-O-COPY", T0 - timedelta(minutes=30), 0.0)
    try:
        after = pipe.availability([i], T0)[0]
    finally:
        pipe.cache.clear()
    assert after < 0.5 * before
