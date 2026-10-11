from collections import Counter
from datetime import datetime

from beliefnav_sim import need_world as nw

WORLD = nw.build()
NEEDS = nw.generate(WORLD, 3000, seed=7)


def test_world_has_objects_hours_and_timetables():
    labels = {p.node.label for p in WORLD.places.values()}
    assert {"Print and copy counter", "Water dispenser", "Charging station"} <= labels
    assert len(WORLD.timetables) >= 40
    assert WORLD.help_desk in WORLD.places


def test_opening_hours_and_timetables_decide_availability():
    copy = "F4-O-COPY"
    assert WORLD.available(copy, datetime(2026, 10, 12, 10, 0, tzinfo=nw.IST))
    assert not WORLD.available(copy, datetime(2026, 10, 12, 18, 0, tzinfo=nw.IST))
    assert not WORLD.available(copy, datetime(2026, 10, 18, 10, 0, tzinfo=nw.IST)), (
        "Sunday"
    )
    tid = next(iter(WORLD.timetables))
    slot = WORLD.timetables[tid].slots[0]
    room = next(
        p for p, pl in WORLD.places.items() if pl.node.knowledge.timetable_id == tid
    )
    day = 11 + slot.day
    hour = int(slot.start[:2])
    assert not WORLD.available(room, datetime(2026, 10, day, hour, 10, tzinfo=nw.IST))


def test_needs_cover_every_class_and_split_by_template():
    classes = Counter(n.need_class for n in NEEDS)
    assert set(classes) == set(nw.NEED_CLASSES)
    for split in nw.SPLITS:
        templates = {(n.intent, n.template) for n in NEEDS if n.split == split}
        others = {(n.intent, n.template) for n in NEEDS if n.split != split}
        assert not templates & others


def test_satisfying_sets_match_the_world():
    for n in NEEDS[:300]:
        if n.intent == "named_place":
            assert len(n.satisfying) == 1
            continue
        intent = next(i for i in nw.INTENTS if i.name == n.intent)
        assert n.satisfying == WORLD.satisfying(intent, n.time_local)
        for pid in n.satisfying:
            assert intent.affordance in WORLD.places[pid].affordances


def test_generation_is_deterministic():
    again = nw.generate(WORLD, 50, seed=7)
    assert [n.model_dump() for n in again] == [n.model_dump() for n in NEEDS[:50]]


def test_outages_match_the_priors_in_the_long_run():
    from datetime import timedelta

    ups = []
    priors = []
    for pid in WORLD.places:
        times = [nw.WEEK_START + timedelta(minutes=15 * k) for k in range(4 * 24 * 7)]
        ups.append(sum(WORLD.working(pid, t) for t in times) / len(times))
        priors.append(WORLD.prior(pid))
    # Averaged over all places the up share is close to the mean prior.
    assert abs(sum(ups) / len(ups) - sum(priors) / len(priors)) < 0.03
    printer = "F5-O-PRINTER-OFFICE"
    assert WORLD.outages[printer], "a 0.7 prior printer is down at some point"


def test_resplit_keeps_templates_together_and_shares():
    again = nw.resplit(NEEDS, seed=3)
    for split in nw.SPLITS:
        templates = {(n.intent, n.template) for n in again if n.split == split}
        others = {(n.intent, n.template) for n in again if n.split != split}
        assert not templates & others
    per_intent = Counter((n.intent, n.split) for n in again)
    intents = {n.intent for n in again}
    for intent in intents:
        kinds = {(n.template, n.split) for n in again if n.intent == intent}
        assert len({t for t, s in kinds if s == "train"}) <= 3
    assert per_intent
    assert [n.split for n in nw.resplit(NEEDS, seed=3)] == [n.split for n in again]
    assert [n.split for n in nw.resplit(NEEDS, seed=4)] != [n.split for n in again]
