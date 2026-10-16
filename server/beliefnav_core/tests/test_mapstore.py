from datetime import UTC, datetime

import pytest

from beliefnav_core import mapstore
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m

WHEN = datetime(2026, 10, 16, tzinfo=UTC)


def files(version="b_v1-00000000"):
    nav = m.NavGraph(
        schema_version=SCHEMA_VERSION, building_id="b", map_version=version,
        floors=[5],
        nodes=[m.NavNode(id="a", floor=5, xyz=[0, 0, 0], kind="CORRIDOR"),
               m.NavNode(id="b", floor=5, xyz=[3, 0, 0], kind="DOOR")],
        edges=[m.NavEdge(id="e0", u="a", v="b", length_m=3, accessible=True,
                         width_m=1.5, floor_change=0, kind="WALK", L_mean=0.5)],
    )  # fmt: skip
    anchors = m.TextAnchorSet(
        schema_version=SCHEMA_VERSION, building_id="b", map_version=version, anchors=[]
    )
    cal = m.ClientCalibration(
        schema_version=SCHEMA_VERSION, map_version=version,
        calibrator_version="prior-v0", ocr_eps_read=0.05, ocr_eps_mis=0.01,
    )  # fmt: skip
    return {
        "nav_graph.json": mapstore.dump(nav),
        "text_anchors.json": mapstore.dump(anchors),
        "calibration_client.json": mapstore.dump(cal),
        "floors/5.png": b"\x89PNG fake",
    }


def bundle(version="b_v1-00000000", **kw):
    return mapstore.render_bundle(files(version), "b", version, [5], WHEN, **kw)


def test_a_rendered_bundle_is_valid_and_zips_round_trip():
    b = bundle()
    assert mapstore.validate_bundle(b) == []
    assert mapstore.unzip_bundle(mapstore.zip_bundle(b)) == b
    # The zip is deterministic, so its hash names the content.
    assert mapstore.zip_bundle(b) == mapstore.zip_bundle(dict(reversed(b.items())))


def test_tampering_missing_files_and_mixed_versions_are_found():
    b = bundle()
    nav = b["nav_graph.json"]
    b["nav_graph.json"] = nav.replace(b'"length_m": 3', b'"length_m": 4')
    assert any("does not match" in p for p in mapstore.validate_bundle(b))
    b = bundle()
    del b["text_anchors.json"]
    assert any("missing" in p for p in mapstore.validate_bundle(b))
    mixed = files()
    mixed["nav_graph.json"] = files("b_v2-11111111")["nav_graph.json"]
    b = mapstore.render_bundle(mixed, "b", "b_v1-00000000", [5], WHEN)
    assert any("disagree" in p for p in mapstore.validate_bundle(b))


def test_size_limit():
    assert any("over" in p for p in mapstore.validate_bundle(bundle(), max_bytes=100))


def test_store_writes_versions_once_and_serves_the_current(tmp_path):
    store = mapstore.MapStore(tmp_path)
    man = m.MapManifest(
        schema_version=SCHEMA_VERSION, building_id="b", map_version="b_v1-00000000",
        created_at=WHEN, floors=[5], files={}, models={}, calibrators={},
    )  # fmt: skip
    store.write("b", "b_v1-00000000", bundle(), {"sfm/x.bin": b"1"}, man)
    assert store.buildings() == ["b"]
    assert store.current("b") == "b_v1-00000000"
    info = store.info("b")
    assert info.floors == [5]
    data = store.bundle_path("b", "b_v1-00000000").read_bytes()
    assert info.bundle_sha256 == mapstore.sha256(data)
    assert mapstore.validate_bundle(mapstore.unzip_bundle(data)) == []
    with pytest.raises(FileExistsError):
        store.write("b", "b_v1-00000000", bundle(), {}, man)


def test_store_rejects_bad_names_and_bundles(tmp_path):
    store = mapstore.MapStore(tmp_path)
    assert store.current("../etc") is None
    assert store.info("nope") is None
    man = m.MapManifest(
        schema_version=SCHEMA_VERSION, building_id="b", map_version="v",
        created_at=WHEN, floors=[5], files={}, models={}, calibrators={},
    )  # fmt: skip
    with pytest.raises(ValueError, match="bad building id"):
        store.write("../b", "v", bundle(), {}, man)
    broken = bundle()
    del broken["manifest.json"]
    with pytest.raises(ValueError, match="invalid bundle"):
        store.write("b", "v", broken, {}, man)


def test_map_version_names_the_content():
    a = mapstore.map_version("b", "v1", {"x": b"1"})
    assert a.startswith("b_v1-") and len(a) == len("b_v1-") + 8
    assert a == mapstore.map_version("b", "v1", {"x": b"1"})
    assert a != mapstore.map_version("b", "v1", {"x": b"2"})


def published(tmp_path):
    store = mapstore.MapStore(tmp_path / "maps")
    v = "b_v1-00000000"
    man = m.MapManifest(
        schema_version=SCHEMA_VERSION, building_id="b", map_version=v,
        created_at=WHEN, floors=[5], files={"big.bin": mapstore.sha256(b"x" * 100)},
        models={}, calibrators={},
    )  # fmt: skip
    scene = m.SceneGraph(
        schema_version=SCHEMA_VERSION, building_id="b", map_version=v,
        nodes=[m.SceneNode(id="r1", kind="ROOM", floor=5, xyz=[3, 0, 0], nav_node="b",
                           label="CR 501", updated_at=WHEN)],
    )  # fmt: skip
    f = files(v)
    f["scene_graph.json"] = mapstore.dump(scene)
    bundle = mapstore.render_bundle(f, "b", v, [5], WHEN)
    big = tmp_path / "big.bin"
    big.write_bytes(b"x" * 100)
    store.write("b", v, bundle, {"big.bin": big}, man)
    return store, v, scene


def test_public_places_hide_restricted_rooms():
    scene = m.SceneGraph(
        schema_version=SCHEMA_VERSION, building_id="b", map_version="v",
        nodes=[
            m.SceneNode(id="r1", kind="ROOM", floor=5, xyz=[0, 0, 0], nav_node="a",
                        label="CR 501", updated_at=WHEN),
            m.SceneNode(id="r2", kind="ROOM", floor=5, xyz=[0, 0, 0], nav_node="a",
                        label="Server room", updated_at=WHEN,
                        knowledge=m.Knowledge(access="RESTRICTED")),
            m.SceneNode(id="f5", kind="FLOOR", floor=5, xyz=[0, 0, 0], nav_node="a",
                        label="Floor 5", updated_at=WHEN),
        ],
    )  # fmt: skip
    assert [p.name for p in mapstore.public_places(scene).places] == ["CR 501"]


def test_republish_replaces_products_and_links_the_rest(tmp_path):
    store, v1, scene = published(tmp_path)
    edited = scene.model_copy(deep=True)
    edited.nodes[0].label = "CR 501 Classroom"
    v2, d = mapstore.republish(
        store, "b", v1, {"scene_graph.json": mapstore.dump(edited)}, "v2", WHEN
    )
    assert v2.startswith("b_v2-") and v2 != v1
    assert store.current("b") == v1  # not current until set
    files = mapstore.unzip_bundle(store.bundle_path("b", v2).read_bytes())
    assert mapstore.validate_bundle(files) == []
    places = m.PublicPlaceSet.model_validate_json(files["poi_public.json"])
    assert [p.name for p in places.places] == ["CR 501 Classroom"]
    big1 = store.version_dir("b", v1) / "big.bin"
    assert (d / "big.bin").stat().st_ino == big1.stat().st_ino  # hard link
    assert store.manifest("b", v2).files["big.bin"] == mapstore.sha256(b"x" * 100)
    store.set_current("b", v2)
    assert store.current("b") == v2
    assert store.versions("b") == [v1, v2]
    with pytest.raises(FileNotFoundError):
        store.set_current("b", "b_v9-deadbeef")
