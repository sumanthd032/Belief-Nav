from datetime import UTC, datetime

import numpy as np

from beliefnav_core.schemas import maps as m
from beliefnav_eval.pj_needs import (
    PjNeedsConfig,
    areas_of,
    base_label,
    config_from,
    jobs,
    request_time,
    split_of,
)


def node(i, label, kind=m.SceneKind.ROOM, caption="", aff=()):
    return m.SceneNode(
        id=i,
        kind=kind,
        floor=5,
        xyz=[0.0, 0.0, 0.0],
        nav_node="n" + i,
        label=label,
        caption=caption,
        affordances=list(aff),
        updated_at=datetime(2026, 10, 25, tzinfo=UTC),
    )


SCENE = m.SceneGraph(
    schema_version="1.0.0",
    building_id="b",
    map_version="b_v1-aaaa",
    nodes=[
        node("a", "ISE-UG-CR 503", aff=["free classroom"]),
        node("b", "ISE-UG-CR 503, second door", aff=["free classroom"]),
        node(
            "c",
            "Dr. X",
            caption="Faculty page: Dr. X: Professor, ISE, Ph.D, Cryptography, IoT",
        ),
        node(
            "d",
            "Dr. Y",
            caption="Faculty page: Dr. Y: Professor, ISE, Ph.D, cryptography",
        ),
        node("w", "Drinking water", m.SceneKind.POI, aff=["drinking water"]),
    ],
)


def test_a_room_and_its_other_doors_are_one_named_job():
    assert base_label("ISE-UG-CR 503, second door") == "ISE-UG-CR 503"
    named = [j for j in jobs(SCENE, PjNeedsConfig()) if j["intent"].startswith("room:")]
    assert {j["intent"]: j["relevant"] for j in named}["room:a"] == ["a", "b"]


def test_need_groups_take_their_places_from_the_affordances():
    by = {j["intent"]: j for j in jobs(SCENE, PjNeedsConfig())}
    assert by["water"]["relevant"] == ["w"]
    assert by["free_classroom"]["relevant"] == ["a", "b"]
    assert by["print"]["relevant"] == []  # nothing in the building
    assert by["area:cryptography"]["relevant"] == ["c", "d"]
    assert "area:iot" not in by  # named on one page only


def test_research_areas_and_splits():
    assert areas_of("Faculty page: Dr. X: Professor, ISE, Ph.D, Big data, IoT") == [
        "big data",
        "iot",
    ]
    assert split_of("water") == split_of("water") in ("dev", "cal")


def test_request_times_are_mostly_in_office_hours():
    rng = np.random.default_rng(0)
    cfg = PjNeedsConfig()
    ts = [request_time(rng, cfg) for _ in range(500)]
    inside = [t.isoweekday() <= 6 and 9 <= t.hour < 17 for t in ts]
    assert 0.7 < np.mean(inside) < 0.9


def test_config_overrides():
    cfg = config_from(["seed=13", "per_group=24", "id_prefix=pj2"])
    assert (cfg.seed, cfg.per_group, cfg.id_prefix) == (13, 24, "pj2")
    assert cfg.per_area == PjNeedsConfig().per_area
    try:
        config_from(["sead=13"])
    except ValueError:
        return
    raise AssertionError("an unknown field must fail")
