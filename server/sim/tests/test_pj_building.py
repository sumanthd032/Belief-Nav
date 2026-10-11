import json
from collections import defaultdict, deque

import numpy as np
import pytest
from jsonclose import texts_close
from jsonschema import Draft202012Validator

from beliefnav_core.paths import schemas_dir
from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.export import schema_path
from beliefnav_sim import pj_building as pj
from beliefnav_sim.bundle import render

BUILT = {case: pj.build(spec) for case, spec in pj.CASES.items()}


@pytest.mark.parametrize("case", sorted(pj.CASES))
def test_committed_fixture_is_current(case):
    root = pj.case_dir(case)
    committed = {
        str(p.relative_to(root)): p.read_text(encoding="utf-8")
        for p in root.rglob("*.json")
    }
    generated = render(BUILT[case])
    assert committed.keys() == generated.keys()
    for name in committed:
        texts_close(committed[name], generated[name], name)


@pytest.mark.parametrize("case", sorted(pj.CASES))
def test_files_match_their_schemas(case):
    files = render(BUILT[case])
    names = {
        "nav_graph.json": "NavGraph",
        "scene_graph.json": "SceneGraph",
        "text_anchors.json": "TextAnchorSet",
        "view_signatures.json": "ViewSignatureSet",
        "poi_public.json": "PublicPlaceSet",
        "calibration_client.json": "ClientCalibration",
        "wifi_fingerprints.json": "WifiFingerprintSet",
        "manifest.json": "BundleManifest",
    }
    for name, model in names.items():
        schema = json.loads(
            schema_path(schemas_dir(), "map", model).read_text(encoding="utf-8")
        )
        Draft202012Validator(schema).validate(json.loads(files[name]))


def _texts(b, kind=None):
    out = defaultdict(set)
    for a in b.anchors.anchors:
        if kind is None or a.kind is kind:
            out[a.floor].add(a.text_raw)
    return out


def test_ise_floor_follows_the_real_naming():
    for b in BUILT.values():
        texts = _texts(b)
        assert {f"CR 5{i:02d}" for i in range(1, 11)} <= texts[5]
        assert {f"LAB {i}" for i in range(1, 6)} <= texts[5]
        assert "ISE DEPARTMENT OFFICE" in texts[5]


def test_worst_case_repeats_lab_names_on_every_floor():
    texts = _texts(BUILT["worst"])
    labs = {f"LAB {i}" for i in range(1, 6)}
    assert all(labs <= texts[f] for f in (4, 5, 6))


def test_mild_case_has_labs_only_on_the_ise_floor():
    texts = _texts(BUILT["mild"])
    assert not any(t.startswith("LAB") for t in texts[4] | texts[6])
    assert {f"CR 4{i}" for i in range(11, 16)} <= texts[4]


def test_cabin_names_are_invented_and_differ_by_floor():
    names = _texts(BUILT["worst"], m.TextKind.NAME)
    cabins = {f: {t for t in ts if t.startswith("DR.")} for f, ts in names.items()}
    assert len(cabins[5]) == pj.CABINS_PER_FLOOR
    assert not (cabins[4] & cabins[5]) and not (cabins[5] & cabins[6])


def test_floors_share_one_layout():
    b = BUILT["worst"]

    def layout(f):
        return {(n.kind, n.xyz[0], n.xyz[2]) for n in b.nav.nodes if n.floor == f}

    assert layout(4) == layout(5) == layout(6)


def _reachable(b, start, accessible_only):
    adj = defaultdict(list)
    for e in b.nav.edges:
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


def test_connected_with_three_staircases_and_one_lift():
    b = BUILT["worst"]
    every = {n.id for n in b.nav.nodes}
    assert _reachable(b, "F5-C-00", False) == every
    assert _reachable(b, "F5-C-00", True) == every
    between = [e for e in b.nav.edges if e.floor_change != 0]
    assert sum(e.kind is m.EdgeKind.STAIRS for e in between) == 6
    assert sum(e.kind is m.EdgeKind.LIFT for e in between) == 3


def test_floor_is_a_double_loop():
    b = BUILT["worst"]
    corridor = [n for n in b.nav.nodes if n.floor == 5 and n.kind in _WALK]
    assert len(corridor) == len(pj.corridor_points(b.spec))
    junctions = [n for n in corridor if n.kind is m.NavNodeKind.JUNCTION]
    assert len(junctions) == 6
    walk = [e for e in b.nav.edges if e.u.startswith("F5-C") and e.v.startswith("F5-C")]
    # Corridor edges minus nodes plus one: the number of independent loops.
    assert len(walk) - len(corridor) + 1 == 2


_WALK = (m.NavNodeKind.CORRIDOR, m.NavNodeKind.JUNCTION)


def test_wifi_fingerprints_favour_the_own_floor():
    b = BUILT["worst"]
    aps = {ap.bssid_hash: ap.floor for ap in pj.access_points(b.spec)}
    corridor = [n for n in b.nav.nodes if n.kind in _WALK]
    assert len(b.wifi.fingerprints) == len(corridor)
    for fp in b.wifi.fingerprints:
        assert aps[fp.aps[0].bssid_hash] == fp.floor


def _descriptors(b):
    nodes = {n.id: n for n in b.nav.nodes}
    out = {}
    for sg in b.signatures.signatures:
        n = nodes[sg.node]
        v = np.asarray(sg.descriptor, dtype=float)
        out[(n.floor, round(n.xyz[0]), round(n.xyz[2]), sg.bin)] = v / np.linalg.norm(v)
    return out


def test_views_are_aliased_across_floors_and_by_the_half_turn():
    b = BUILT["worst"]
    assert len(b.signatures.signatures) == 3 * len(pj.corridor_points(b.spec)) * 8
    d = _descriptors(b)
    w, dep = round(b.spec.width_m), round(b.spec.depth_m)
    floor_sim, twin_sim = [], []
    for (f, x, z, k), v in d.items():
        floor_sim.append(v @ d[(4 if f != 4 else 5, x, z, k)])
        twin = d.get((f, w - x, dep - z, (k + 4) % 8))
        if twin is not None and (w - x, dep - z) != (x, z):
            twin_sim.append(v @ twin)
    keys = list(d)
    rng = np.random.default_rng(0)
    other_sim = [
        d[keys[i]] @ d[keys[j]] for i, j in rng.integers(len(keys), size=(500, 2))
    ]
    assert np.median(floor_sim) > 0.95
    assert np.median(twin_sim) > 0.85
    assert np.median(np.abs(other_sim)) < 0.4


def test_murals_differ_by_floor_and_break_the_look_alikes():
    b = BUILT["worst"]
    titles = _texts(b, m.TextKind.GENERIC)
    assert "DATA" in titles[5]
    assert not set(pj.MURALS[4]) & set(pj.MURALS[5])
    d = _descriptors(b)
    # Looking north up the west vertical corridor faces floor 5's first mural.
    x, z = b.spec.vertical_x_m[0], 9.0
    seen = d[(5, round(x), round(z), 0)]
    assert seen @ d[(4, round(x), round(z), 0)] < 0.8
