import json
from collections import defaultdict, deque

import numpy as np
import pytest
from jsonclose import texts_close
from jsonschema import Draft202012Validator

from beliefnav_core.config import BeliefConfig, RoutingConfig
from beliefnav_core.paths import schemas_dir
from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.export import schema_path
from beliefnav_sim import mini_building as mb

BUILDING = mb.build()
FILES = mb.render(BUILDING)
SCHEMA_OF = {
    "nav_graph.json": "NavGraph",
    "scene_graph.json": "SceneGraph",
    "text_anchors.json": "TextAnchorSet",
    "view_signatures.json": "ViewSignatureSet",
    "poi_public.json": "PublicPlaceSet",
    "calibration_client.json": "ClientCalibration",
    "manifest.json": "BundleManifest",
    "floors/2.json": "FloorRaster",
    "floors/3.json": "FloorRaster",
}


def test_committed_fixture_is_current():
    root = mb.default_dir()
    committed = {
        str(p.relative_to(root)): p.read_text(encoding="utf-8")
        for p in root.rglob("*.json")
    }
    assert committed.keys() == FILES.keys()
    for name in committed:
        texts_close(committed[name], FILES[name], name)


def test_generation_is_deterministic_and_versioned():
    assert mb.render(mb.build()) == FILES
    assert BUILDING.map_version == f"mini_v0-{BUILDING.spec.config_hash()[:8]}"
    manifest = json.loads(FILES["manifest.json"])
    assert set(manifest["files"]) == set(FILES) - {"manifest.json"}


@pytest.mark.parametrize("name", sorted(SCHEMA_OF))
def test_files_match_their_schemas(name):
    schema = json.loads(
        schema_path(schemas_dir(), "map", SCHEMA_OF[name]).read_text(encoding="utf-8")
    )
    data = json.loads(FILES[name])
    Draft202012Validator(schema).validate(data)
    assert (
        data["map_version"] == BUILDING.map_version if "map_version" in data else True
    )


def _geometry(floor: int) -> set[tuple[str, float, float]]:
    kinds = {
        m.NavNodeKind.CORRIDOR,
        m.NavNodeKind.JUNCTION,
        m.NavNodeKind.DOOR,
        m.NavNodeKind.STAIRS,
        m.NavNodeKind.LIFT,
    }
    return {
        (n.kind, n.xyz[0], n.xyz[2])
        for n in BUILDING.nav.nodes
        if n.floor == floor and n.kind in kinds
    }


def test_floors_have_identical_corridors():
    assert BUILDING.nav.floors == [2, 3]
    assert _geometry(2) == _geometry(3)
    heights = {n.floor: n.xyz[1] for n in BUILDING.nav.nodes}
    assert heights[3] - heights[2] == pytest.approx(BUILDING.spec.floor_height_m)


def test_room_numbers_differ_only_in_the_floor_digit():
    codes = defaultdict(set)
    for a in BUILDING.anchors.anchors:
        if a.kind is m.TextKind.ROOM_CODE:
            codes[a.floor].add(a.text_norm)
    assert len(codes[2]) == 8
    assert {c.replace("ISE2", "ISE3", 1) for c in codes[2]} == codes[3]


def test_generic_signs_repeat_on_both_floors():
    generic = defaultdict(set)
    for a in BUILDING.anchors.anchors:
        if a.kind is m.TextKind.GENERIC:
            generic[a.text_norm].add(a.floor)
    assert generic["EXIT"] == {2, 3}
    assert generic["FIREEXTINGUISHER"] == {2, 3}


def _reachable(start: str, accessible_only: bool) -> set[str]:
    adj = defaultdict(list)
    for e in BUILDING.nav.edges:
        if accessible_only and not e.accessible:
            continue
        adj[e.u].append(e.v)
        if e.bidirectional:
            adj[e.v].append(e.u)
    seen, todo = {start}, deque([start])
    while todo:
        for nxt in adj[todo.popleft()]:
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return seen


def test_graph_is_connected_with_and_without_stairs():
    every = {n.id for n in BUILDING.nav.nodes}
    assert _reachable("F2-ENT", accessible_only=False) == every
    assert _reachable("F2-ENT", accessible_only=True) == every


def test_stairs_and_lift_join_the_floors():
    between = [e for e in BUILDING.nav.edges if e.floor_change != 0]
    stairs = [e for e in between if e.kind is m.EdgeKind.STAIRS]
    lift = [e for e in between if e.kind is m.EdgeKind.LIFT]
    assert len(stairs) == 1 and not stairs[0].accessible
    assert len(lift) == 1 and lift[0].accessible
    r = RoutingConfig()
    assert lift[0].length_m == pytest.approx(
        (r.lift_wait_s + r.lift_s_per_floor) * r.walk_speed_m_s
    )


def test_places_with_opening_hours():
    with_hours = [n for n in BUILDING.scene.nodes if n.knowledge.hours]
    assert {n.label for n in with_hours} >= {"Xerox counter", "Library reading room"}
    xerox = next(n for n in BUILDING.scene.nodes if n.label == "Xerox counter")
    assert "print" in xerox.affordances
    nav_ids = {n.id for n in BUILDING.nav.nodes}
    assert all(n.nav_node in nav_ids for n in BUILDING.scene.nodes)


def test_legibility_follows_the_character_height():
    min_px = BeliefConfig().text.min_char_px
    for a in BUILDING.anchors.anchors:
        expected = BUILDING.spec.legibility_focal_px * a.char_height_m / min_px
        assert a.legibility_m == pytest.approx(expected)
    plate = next(a for a in BUILDING.anchors.anchors if a.kind is m.TextKind.ROOM_CODE)
    assert plate.legibility_m == pytest.approx(2.34375)


def test_view_signatures_cover_every_place_and_are_aliased_across_floors():
    sigs = BUILDING.signatures
    places = [
        n
        for n in BUILDING.nav.nodes
        if n.kind in (m.NavNodeKind.CORRIDOR, m.NavNodeKind.JUNCTION)
    ]
    assert len(sigs.signatures) == len(places) * sigs.heading_bins
    # The same place and bin on the other floor looks almost the same.
    assert min(s.alias_score for s in sigs.signatures) > 0.9
    by_key = {(s.node, s.bin): np.array(s.descriptor, float) for s in sigs.signatures}
    a, b = by_key[("F2-C-01", 0)], by_key[("F3-C-01", 0)]
    assert a @ b / np.linalg.norm(a) / np.linalg.norm(b) > 0.9


def test_room_plates_are_legible_from_the_corridor():
    anchors = {a.id: a for a in BUILDING.anchors.anchors}
    seen = defaultdict(set)
    for s in BUILDING.signatures.signatures:
        for t in s.text_ids:
            if anchors[t].kind is m.TextKind.ROOM_CODE:
                seen[anchors[t].floor].add(anchors[t].text_norm)
    assert len(seen[2]) == 8 and len(seen[3]) == 8
    # Facing south at x = 4 on floor 2, the plate of ISE-201 is in view.
    s = next(
        s for s in BUILDING.signatures.signatures if (s.node, s.bin) == ("F2-C-01", 0)
    )
    assert any(anchors[t].text_norm == "ISE201" for t in s.text_ids)
