from datetime import UTC, datetime

import numpy as np
import pytest

from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m
from beliefnav_map import publish

WHEN = datetime(2026, 10, 16, tzinfo=UTC)


@pytest.mark.parametrize(
    ("raw", "alias"),
    [
        ("ISE - UG - CR 504", "CR 504"),
        ("LAB 501", "LAB 501"),
        ("CR504", "CR 504"),
        ("PROJECT LAB 503", "LAB 503"),
        ("HOD", None),
        ("Seminar Hall", None),
    ],
)
def test_room_alias(raw, alias):
    assert publish.room_alias(raw) == alias


def nav():
    nodes = [
        m.NavNode(id="a", floor=5, xyz=[0, 0, 0], kind="CORRIDOR"),
        m.NavNode(id="d", floor=5, xyz=[2, 0, 1], kind="DOOR"),
        m.NavNode(id="p", floor=5, xyz=[4, 0, 0], kind="POI"),
        m.NavNode(id="l", floor=5, xyz=[6, 0, 0], kind="LIFT"),
    ]
    edges = [
        m.NavEdge(id=f"e{i}", u="a", v=n, length_m=1, accessible=True, width_m=2,
                  floor_change=0, kind="WALK", L_mean=0.5)
        for i, n in enumerate(["d", "p", "l"])
    ]  # fmt: skip
    return m.NavGraph(
        schema_version=SCHEMA_VERSION, building_id="b", map_version="v",
        floors=[5], nodes=nodes, edges=edges,
    )  # fmt: skip


def test_place_graph_rooms_and_places():
    anchor = m.TextAnchor(
        id="ta1", text_raw="ISE - UG - CR 504", text_norm="ISEUGCR504",
        kind="ROOM_CODE", floor=5, xyz=[2, 1.6, 1.2], normal=[0, 0, -1], n_obs=3,
        legibility_m=6, char_height_m=0.04, ocr_conf=0.95,
    )  # fmt: skip
    labels = {"d": "ISE - UG - CR 504", "p": "drinking water", "l": "lift door"}
    scene, places = publish.place_graph(nav(), labels, [anchor], "b", "v", WHEN)
    rooms = [n for n in scene.nodes if n.kind == m.SceneKind.ROOM]
    assert len(rooms) == 1
    assert rooms[0].aliases == ["CR 504"]
    assert rooms[0].text_anchor_ids == ["ta1"]
    assert rooms[0].nav_node == "d"
    names = {p.name for p in places.places}
    assert names == {"ISE - UG - CR 504", "Drinking water", "Lift door"}
    assert any(n.kind == m.SceneKind.FLOOR for n in scene.nodes)


def test_tapped_places_sit_on_their_object():
    labels = {"d": "ISE - UG - CR 504", "l": "lift door"}
    pos = {"l": [6.0, 0.0, 1.8], "d": [9.0, 0.0, 9.0]}
    scene, _ = publish.place_graph(nav(), labels, [], "b", "v", WHEN, pos)
    by = {n.nav_node: n for n in scene.nodes if n.kind != m.SceneKind.FLOOR}
    assert by["l"].xyz == [6.0, 0.0, 1.8]  # on the lift door, reached through "l"
    assert by["d"].xyz == [2.0, 0.0, 1.0]  # rooms stay at their door node


def test_raster_frame():
    mask = np.zeros((30, 50), dtype=bool)
    mask[10:20, :] = True
    png, r = publish.raster(mask, [-3.0, 2.0, 0.1, 0.0], 5)
    assert png.startswith(b"\x89PNG")
    assert (r.width_px, r.height_px, r.metres_per_px) == (50, 30, 0.1)
    assert (r.origin_x_m, r.origin_z_m) == (-3.0, 2.0)
