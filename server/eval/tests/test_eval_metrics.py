import numpy as np
import pytest

from beliefnav_eval import engine, metrics, runs
from beliefnav_eval.runs import SessionResult, Tick


def tick(t, committed=True, wmax=0.99, floor_ok=True, err=0.3):
    return Tick(
        t_s=t,
        committed=committed,
        wmax=wmax,
        entropy=0.1,
        best_floor=5,
        true_floor=5,
        error_m=err,
        action="GUIDE",
        state="COMMITTED",
        vertical_error_m=0.1 if floor_ok else 3.6,
    )


def test_tick_correctness_uses_alert_limit_and_half_storey():
    assert tick(0).correct
    assert not tick(0, err=2.5).correct
    assert not tick(0, floor_ok=False).correct
    on_stairs = Tick(0, True, 0.99, 0.1, 4, 5, 0.2, "GUIDE", "COMMITTED", 1.2)
    assert on_stairs.correct, "half a storey or less is the right floor, labels aside"


def test_integrity_counts_per_tick():
    s = SessionResult(
        "a",
        [tick(0, committed=False), tick(1), tick(2, floor_ok=False), tick(3, wmax=0.5)],
    )
    i = metrics.integrity([s], 0.97)
    assert i.availability == pytest.approx(2 / 4)
    assert i.misleading == pytest.approx(1 / 4)
    assert i.wrong_floor == pytest.approx(1 / 4)
    low = metrics.integrity([s], 0.4)
    assert low.availability == pytest.approx(3 / 4)


def test_time_to_correct_commit():
    s = SessionResult("a", [tick(0, committed=False), tick(1, floor_ok=False), tick(2)])
    assert metrics.time_to_correct_commit(s, 0.97) == 2
    assert (
        metrics.time_to_correct_commit(
            SessionResult("b", [tick(0, committed=False)]), 0.9
        )
        is None
    )


def test_ltt_certifies_only_safe_thresholds():
    rng = np.random.default_rng(1)
    sessions = []
    for _ in range(300):
        ticks = []
        for t in range(100):
            w = rng.uniform(0.5, 1.0)
            # Below 0.9 the heaviest hypothesis is wrong a quarter of the time.
            ok = w >= 0.9 or rng.random() > 0.25
            ticks.append(tick(t, wmax=w, floor_ok=ok))
        sessions.append(SessionResult("s", ticks))
    taus = (0.6, 0.8, 0.9, 0.95, 0.99)
    certified, pvalues = metrics.certify_tau(sessions, taus, alpha=0.01, delta=0.1)
    assert 0.95 in certified and 0.99 in certified
    assert 0.6 not in certified
    assert len(pvalues) == len(taus)


@pytest.mark.skipif(not engine.available(), reason="replay runner not built")
def test_engine_runs_simulated_sessions():
    from beliefnav_core.paths import fixtures_dir
    from beliefnav_sim.session import SimConfig
    from beliefnav_sim.world import World

    world = World.pj("worst")
    sessions = runs.generate(world, SimConfig(), 2, seed=3)
    with engine.Engine(fixtures_dir() / "buildings/pj_sim_worst") as eng:
        results = [runs.run_open_loop(eng, ev, sc.session_id) for sc, ev, _ in sessions]
    assert all(len(r.ticks) > 10 for r in results)
    assert all(r.duration_s > 0 for r in results)


@pytest.mark.skipif(not engine.available(), reason="replay runner not built")
def test_engine_answers_the_phone_query_schedule():
    from beliefnav_core.paths import fixtures_dir

    with engine.Engine(fixtures_dir() / "buildings/pj_sim_worst") as eng:
        due = [eng.query_due(int(t * 1e9), 0.0) for t in (0.0, 0.5, 1.6)]
        late = eng.query_due(int(2.0 * 1e9), 0.0, tracking=False)
    assert due == ["COLD", None, "NORMAL"] and late is None


def test_floor_posterior_sums_components_per_floor():
    comps = [(5, 0.6), (5, 0.2), (6, 0.2)]
    assert metrics.floor_posterior(comps, [4, 5, 6]) == pytest.approx([0, 0.8, 0.2])
    # A large temperature flattens the components, not the floors.
    flat = metrics.floor_posterior(comps, [4, 5, 6], t=1e6)
    assert flat == pytest.approx([0, 2 / 3, 1 / 3], abs=1e-4)


def test_floor_temperature_undoes_overconfidence():
    rng = np.random.default_rng(4)
    floors = [4, 5, 6]
    comps, labels = [], []
    for _ in range(4000):
        p = rng.dirichlet([1.0, 1.0, 1.0])
        # The belief reports p squared: overconfident, undone by t = 2.
        w = p**2 / np.sum(p**2)
        comps.append(list(zip(floors, w, strict=True)))
        labels.append(rng.choice(3, p=p))
    labels = np.array(labels)
    t = metrics.fit_floor_temperature(comps, labels, floors)
    assert t == pytest.approx(2.0, rel=0.1)
    before = metrics.floor_reliability(comps, labels, floors, 1.0).ece
    after = metrics.floor_reliability(comps, labels, floors, t).ece
    assert after < 0.03 < before
