import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from beliefnav_api.app import create_app
from beliefnav_api.studio.accounts import AccountStore, Role
from beliefnav_api.studio.drafts import DraftStore
from beliefnav_api.studio.routes import Studio
from beliefnav_core import mapstore
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m

WHEN = datetime(2026, 10, 16, tzinfo=UTC)
V1 = "b_v1-00000000"


def head(**kw):
    return {"schema_version": SCHEMA_VERSION, "map_version": V1, **kw}


def products():
    nav = m.NavGraph(
        **head(building_id="b"),
        floors=[5],
        nodes=[
            m.NavNode(id="n0", floor=5, xyz=[0, 0, 0], kind="CORRIDOR"),
            m.NavNode(id="n1", floor=5, xyz=[4, 0, 0], kind="DOOR"),
        ],
        edges=[
            m.NavEdge(
                id="e0",
                u="n0",
                v="n1",
                length_m=4,
                accessible=True,
                width_m=1.5,
                floor_change=0,
                kind="WALK",
                L_mean=0.5,
            )
        ],
    )
    scene = m.SceneGraph(
        **head(building_id="b"),
        nodes=[
            m.SceneNode(
                id="s_n1",
                kind="ROOM",
                floor=5,
                xyz=[4, 0, 0],
                nav_node="n1",
                label="CR 501",
                updated_at=WHEN,
            )
        ],
    )
    anchors = m.TextAnchorSet(**head(building_id="b"), anchors=[])
    return nav, scene, anchors


@pytest.fixture
def studio(tmp_path):
    data = tmp_path / "data"
    run = data / "mapping_runs" / "r1"
    (run / "stages" / "pois").mkdir(parents=True)
    img = run / "stages" / "keyframes" / "k.jpg"
    img.parent.mkdir(parents=True)
    from PIL import Image

    Image.new("RGB", (64, 48), (200, 50, 50)).save(img)
    proposal = {
        "id": "poi_f5_0",
        "label": "fire extinguisher",
        "floor": 5,
        "xyz": [3.6, 1.0, 0.4],
        "n_views": 3,
        "score_max": 0.5,
        "score_mean": 0.4,
        "best_view": {"keyframe": "k", "image": str(img), "box": [10, 10, 30, 30]},
        "status": "proposed",
    }
    (run / "stages" / "pois" / "pois.json").write_text(
        json.dumps({"proposals": [proposal]})
    )
    nav, scene, anchors = products()
    files = {
        "nav_graph.json": mapstore.dump(nav),
        "scene_graph.json": mapstore.dump(scene),
        "text_anchors.json": mapstore.dump(anchors),
        "calibration_client.json": mapstore.dump(
            m.ClientCalibration(
                **head(),
                calibrator_version="prior-v0",
                ocr_eps_read=0.05,
                ocr_eps_mis=0.01,
            )
        ),
        "poi_public.json": mapstore.dump(mapstore.public_places(scene)),
    }
    bundle = mapstore.render_bundle(files, "b", V1, [5], WHEN)
    server = {k: files[k] for k in mapstore.PRODUCTS}
    server["run.json"] = json.dumps(
        {"command": "beliefnav-map run S --name r1"}
    ).encode()
    man = m.MapManifest(
        **head(building_id="b"),
        created_at=WHEN,
        floors=[5],
        files={k: mapstore.sha256(v) for k, v in server.items()},
        models={},
        calibrators={},
    )
    maps = mapstore.MapStore(data / "maps")
    maps.write("b", V1, bundle, server, man)
    write_calibrators(data, V1)  # every published version is calibrated
    accounts = AccountStore(tmp_path / "accounts.json")
    pw = {
        "ada": accounts.create("ada", Role.ADMIN),
        "rev": accounts.create("rev", Role.REVIEWER),
    }
    app = create_app()
    app.state.maps = maps
    app.state.studio = Studio(
        accounts, DraftStore(data / "studio" / "drafts", maps, data), maps
    )
    return TestClient(app, client=("127.0.0.1", 50000)), pw, maps


def sign_in(client, user, password, new="a-long-new-password"):
    r = client.post("/v1/studio/login", json={"user": user, "password": password})
    assert r.status_code == 200
    tok = {"Authorization": f"Bearer {r.json()['token']}"}
    if r.json()["must_change"]:
        r2 = client.post(
            "/v1/studio/password", json={"old": password, "new": new}, headers=tok
        )
        assert r2.status_code == 204
    return tok


def test_sign_in_and_one_time_password(studio):
    client, pw, _ = studio
    assert (
        client.post(
            "/v1/studio/login", json={"user": "ada", "password": "x"}
        ).status_code
        == 401
    )
    r = client.post("/v1/studio/login", json={"user": "ada", "password": pw["ada"]})
    tok = {"Authorization": f"Bearer {r.json()['token']}"}
    assert r.json()["must_change"] is True
    assert client.get("/v1/studio/buildings", headers=tok).status_code == 403
    short = client.post(
        "/v1/studio/password", json={"old": pw["ada"], "new": "short"}, headers=tok
    )
    assert short.status_code == 422
    sign_in(client, "ada", pw["ada"])
    assert client.get("/v1/studio/buildings", headers=tok).status_code == 200
    assert client.get("/v1/studio/buildings").status_code == 401


def test_draft_edit_accept_diff_publish_and_roll_back(studio):
    client, pw, maps = studio
    tok = sign_in(client, "ada", pw["ada"])
    b = client.get("/v1/studio/buildings", headers=tok).json()
    assert b[0]["current"] == V1
    d = client.post("/v1/studio/buildings/b/drafts", json={}, headers=tok)
    assert d.status_code == 201
    did = d.json()["id"]
    scene = client.get(f"/v1/studio/drafts/{did}/scene_graph", headers=tok).json()
    scene["nodes"][0]["label"] = "CR 501 Classroom"
    scene["nodes"][0]["knowledge"] = {
        "hours": [{"days": [1, 2, 3, 4, 5], "open": "08:30", "close": "16:30"}]
    }
    assert (
        client.put(
            f"/v1/studio/drafts/{did}/scene_graph", json=scene, headers=tok
        ).status_code
        == 204
    )
    props = client.get(f"/v1/studio/drafts/{did}/proposals/list", headers=tok).json()
    assert [p["status"] for p in props] == ["proposed"]
    crop = client.get(
        f"/v1/studio/drafts/{did}/proposals/poi_f5_0/crop.jpg", headers=tok
    )
    assert crop.status_code == 200 and crop.headers["content-type"] == "image/jpeg"
    acc = client.post(
        f"/v1/studio/drafts/{did}/proposals/poi_f5_0",
        json={"decision": "accept"},
        headers=tok,
    )
    assert acc.json()["status"] == "accepted"
    again = client.post(
        f"/v1/studio/drafts/{did}/proposals/poi_f5_0",
        json={"decision": "reject"},
        headers=tok,
    )
    assert again.status_code == 422
    diff = client.get(f"/v1/studio/drafts/{did}/diff/summary", headers=tok).json()
    assert diff["scene_graph"]["places"]["changed"] == ["s_n1"]
    assert diff["scene_graph"]["places"]["added"] == ["s_poi_f5_0"]
    cal = maps.root.parent / "localization" / V1 / "calibrators"
    cal.mkdir(parents=True, exist_ok=True)
    (cal / "p_correct.json").write_text('{"version": "logistic-v1"}')
    (cal / "cov_inflation.json").write_text('{"factor": 239.0}')
    pub = client.post(f"/v1/studio/drafts/{did}/publish", headers=tok)
    assert pub.status_code == 200
    v2 = pub.json()["published_version"]
    assert maps.current("b") == v2
    carried = maps.root.parent / "localization" / v2 / "calibrators"
    assert (carried / "p_correct.json").read_text() == '{"version": "logistic-v1"}'
    assert json.loads((carried / "carried_from.json").read_text()) == {
        "map_version": V1,
        "fitted_on": V1,
        "draft": did,
    }
    files = mapstore.unzip_bundle(maps.bundle_path("b", v2).read_bytes())
    assert mapstore.validate_bundle(files) == []
    names = [p["name"] for p in json.loads(files["poi_public.json"])["places"]]
    assert names == ["CR 501 Classroom", "Fire extinguisher"]
    edit = client.put(f"/v1/studio/drafts/{did}/scene_graph", json=scene, headers=tok)
    assert edit.status_code == 409  # a published draft is closed
    roll = client.post(
        "/v1/studio/buildings/b/current", json={"map_version": V1}, headers=tok
    )
    assert roll.status_code == 204 and maps.current("b") == V1
    vs = client.get("/v1/studio/buildings", headers=tok).json()[0]["versions"]
    new = next(v for v in vs if v["map_version"] == v2)
    assert new["published_by"] == "ada" and new["draft"] == did
    assert new["bundle_sha256"] == mapstore.sha256(
        maps.bundle_path("b", v2).read_bytes()
    )
    assert [v["current"] for v in vs] == [v["map_version"] == V1 for v in vs]
    log = client.get(f"/v1/studio/drafts/{did}/edits", headers=tok).json()
    assert [e["kind"] for e in log] == [
        "put_scene_graph",
        "accept_proposal",
        "publish",
    ]


def test_reviewer_limits(studio):
    client, pw, _ = studio
    admin = sign_in(client, "ada", pw["ada"])
    rev = sign_in(client, "rev", pw["rev"])
    did = client.post("/v1/studio/buildings/b/drafts", json={}, headers=admin).json()[
        "id"
    ]
    assert (
        client.post("/v1/studio/buildings/b/drafts", json={}, headers=rev).status_code
        == 403
    )
    nav = client.get(f"/v1/studio/drafts/{did}/nav_graph", headers=rev).json()
    assert (
        client.put(
            f"/v1/studio/drafts/{did}/nav_graph", json=nav, headers=rev
        ).status_code
        == 403
    )
    scene = client.get(f"/v1/studio/drafts/{did}/scene_graph", headers=rev).json()
    scene["nodes"][0]["knowledge"] = {"access": "RESTRICTED"}
    assert (
        client.put(
            f"/v1/studio/drafts/{did}/scene_graph", json=scene, headers=rev
        ).status_code
        == 204
    )
    scene["nodes"][0]["xyz"] = [9, 0, 0]
    assert (
        client.put(
            f"/v1/studio/drafts/{did}/scene_graph", json=scene, headers=rev
        ).status_code
        == 403
    )
    assert (
        client.post(f"/v1/studio/drafts/{did}/publish", headers=rev).status_code == 403
    )


def test_graph_edits_are_checked(studio):
    client, pw, _ = studio
    tok = sign_in(client, "ada", pw["ada"])
    did = client.post("/v1/studio/buildings/b/drafts", json={}, headers=tok).json()[
        "id"
    ]
    nav = client.get(f"/v1/studio/drafts/{did}/nav_graph", headers=tok).json()
    broken = {**nav, "nodes": [n for n in nav["nodes"] if n["id"] != "n1"]}
    r = client.put(f"/v1/studio/drafts/{did}/nav_graph", json=broken, headers=tok)
    assert r.status_code == 422  # an edge and a place would lose their node
    qa = client.get(f"/v1/studio/drafts/{did}/qa/checks", headers=tok).json()
    assert qa["floors"]["5"]["pieces"] == [2]


def test_studio_routes_do_not_take_device_keys(studio):
    client, _, _ = studio
    r = client.get("/v1/studio/buildings", headers={"X-API-Key": "bn_x_y"})
    assert r.status_code == 401
    assert client.get("/v1/buildings/b").status_code in (401, 503)


def test_merge_a_duplicate_proposal(studio):
    client, pw, _ = studio
    tok = sign_in(client, "ada", pw["ada"])
    did = client.post("/v1/studio/buildings/b/drafts", json={}, headers=tok).json()[
        "id"
    ]
    bad = client.post(
        f"/v1/studio/drafts/{did}/proposals/poi_f5_0",
        json={"decision": "merge", "target": "nope"},
        headers=tok,
    )
    assert bad.status_code == 422
    ok = client.post(
        f"/v1/studio/drafts/{did}/proposals/poi_f5_0",
        json={"decision": "merge", "target": "s_n1"},
        headers=tok,
    )
    assert ok.json()["status"] == "merged" and ok.json()["merged_into"] == "s_n1"
    scene = client.get(f"/v1/studio/drafts/{did}/scene_graph", headers=tok).json()
    assert [n["id"] for n in scene["nodes"]] == ["s_n1"]


def test_timetable_import_matches_rooms_and_reports_the_rest(studio):
    client, pw, maps = studio
    tok = sign_in(client, "ada", pw["ada"])
    did = client.post("/v1/studio/buildings/b/drafts", json={}, headers=tok).json()[
        "id"
    ]
    csv_text = (
        "room,day,start,end,label\n"
        "CR 501,Mon,9:00,10:00,Data structures\n"
        "cr501,2,10.00,11:00,Networks\n"
        "LAB 999,3,09:00,10:00,Unknown lab\n"
    )
    r = client.post(
        f"/v1/studio/drafts/{did}/timetables/import",
        json={"csv": csv_text},
        headers=tok,
    )
    assert r.status_code == 200
    assert r.json() == {"rooms": 1, "slots": 2, "unmatched": ["LAB 999"]}
    tts = client.get(f"/v1/studio/drafts/{did}/timetables/list", headers=tok).json()
    assert [s["start"] for s in tts[0]["slots"]] == ["09:00", "10:00"]
    scene = client.get(f"/v1/studio/drafts/{did}/scene_graph", headers=tok).json()
    assert scene["nodes"][0]["knowledge"]["timetable_id"] == "tt_s_n1"
    bad = client.post(
        f"/v1/studio/drafts/{did}/timetables/import",
        json={"csv": "room,day,start,end,label\nCR 501,Funday,9:00,10:00,x\n"},
        headers=tok,
    )
    assert bad.status_code == 422 and "line 2" in bad.json()["detail"]
    v2 = client.post(f"/v1/studio/drafts/{did}/publish", headers=tok).json()[
        "published_version"
    ]
    assert (maps.version_dir("b", v2) / "timetables.json").exists()


def test_studio_page_is_revalidated_and_assets_are_kept(tmp_path):
    from fastapi import FastAPI

    from beliefnav_api.studio.web import StudioFiles

    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html>")
    (tmp_path / "assets" / "app-1a2b.js").write_text("1")
    app = FastAPI()
    app.mount("/studio", StudioFiles(directory=tmp_path, html=True))
    c = TestClient(app)
    assert c.get("/studio/").headers["cache-control"] == "no-cache"
    assert "immutable" in c.get("/studio/assets/app-1a2b.js").headers["cache-control"]


def write_calibrators(data, version):
    cal = data / "localization" / version / "calibrators"
    cal.mkdir(parents=True, exist_ok=True)
    (cal / "p_correct.json").write_text('{"version": "logistic-v1"}')
    (cal / "cov_inflation.json").write_text('{"factor": 239.0}')
    return cal


def test_roll_back_carries_calibrators_within_one_reconstruction(studio):
    import shutil

    client, pw, maps = studio
    data = maps.root.parent
    tok = sign_in(client, "ada", pw["ada"])
    v1_cal = write_calibrators(data, V1)
    did = client.post("/v1/studio/buildings/b/drafts", json={}, headers=tok).json()
    v2 = client.post(f"/v1/studio/drafts/{did['id']}/publish", headers=tok).json()[
        "published_version"
    ]
    shutil.rmtree(v1_cal)  # v1 lost its files; v2 has the carried copy
    roll = client.post(
        "/v1/studio/buildings/b/current", json={"map_version": V1}, headers=tok
    )
    assert roll.status_code == 204 and maps.current("b") == V1
    carried = json.loads((v1_cal / "carried_from.json").read_text())
    assert carried["map_version"] == v2 and carried["rolled_back_by"] == "ada"
    assert carried["fitted_on"] == V1
    # A pipeline publish of its own: another reconstruction, refused.
    other = "b_v9-99999999"
    shutil.copytree(maps.version_dir("b", V1), maps.version_dir("b", other))
    refused = client.post(
        "/v1/studio/buildings/b/current", json={"map_version": other}, headers=tok
    )
    assert refused.status_code == 409 and "refit" in refused.json()["detail"]
    assert maps.current("b") == V1
    write_calibrators(data, other)  # once fitted, it may go live
    assert (
        client.post(
            "/v1/studio/buildings/b/current", json={"map_version": other}, headers=tok
        ).status_code
        == 204
    )
    st = client.app.state.studio.drafts
    assert st.reconstruction_of("b", v2) == V1
    assert st.reconstruction_of("b", other) == other


def test_concurrent_decisions_on_one_draft_keep_both(studio, monkeypatch):
    """Two reviewers deciding at once: each decision reads, changes and writes
    proposals.json, so without the draft lock one of them is lost."""
    import threading
    import time

    from beliefnav_api.studio.drafts import DraftStore

    client, pw, _ = studio
    tok = sign_in(client, "ada", pw["ada"])
    did = client.post("/v1/studio/buildings/b/drafts", json={}, headers=tok).json()[
        "id"
    ]
    store = client.app.state.studio.drafts
    path = store.dir(did) / "proposals.json"
    props = json.loads(path.read_text())["proposals"]
    props.append({**props[0], "id": "poi_f5_1"})
    path.write_text(json.dumps({"proposals": props}))
    read = DraftStore.proposals

    def slow(self, draft_id):
        out = read(self, draft_id)
        time.sleep(0.2)  # widen the read-to-write window
        return out

    monkeypatch.setattr(DraftStore, "proposals", slow)
    threads = [
        threading.Thread(target=store.decide, args=(did, pid, "reject", "ada"))
        for pid in ("poi_f5_0", "poi_f5_1")
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    monkeypatch.setattr(DraftStore, "proposals", read)
    assert [p["status"] for p in store.proposals(did)] == ["rejected", "rejected"]
    assert len(store.edits(did)) == 2 and store.meta(did)["edits"] == 2


def test_account_files_are_private_from_creation(tmp_path, monkeypatch):
    """The account store and the one-time password file are created with
    mode 600, not made private afterwards: chmod is disabled here and the
    umask would otherwise leave them world-readable."""
    import os
    import stat

    from beliefnav_api.studio import accounts

    def no_chmod(*a, **k):
        raise AssertionError("files must be created private, not chmod-ed")

    monkeypatch.setattr(os, "chmod", no_chmod)
    old = os.umask(0)
    try:
        pw = tmp_path / "passwords.txt"
        pw.write_text("")  # an existing file with loose permissions
        fd = os.open(pw, os.O_RDONLY)
        os.fchmod(fd, 0o644)
        os.close(fd)
        store = tmp_path / "accounts.json"
        args = ["--file", str(store), "create", "ada", "admin", "--passwords", str(pw)]
        assert accounts.main(args) == 0
    finally:
        os.umask(old)
    for p in (store, pw):
        assert stat.S_IMODE(p.stat().st_mode) == 0o600, p
    assert pw.read_text().startswith("ada\tadmin\t")
    assert not store.with_suffix(".tmp").exists()


def campus(client):
    """The same app seen from a laptop on the campus Wi-Fi."""
    return TestClient(client.app, client=("10.100.4.7", 50000))


def test_admin_and_mapmaker_sign_in_only_on_the_server(studio):
    client, pw, _ = studio
    far = campus(client)
    r = far.post("/v1/studio/login", json={"user": "ada", "password": pw["ada"]})
    assert r.status_code == 403 and "on the server" in r.json()["detail"]
    rev = far.post("/v1/studio/login", json={"user": "rev", "password": pw["rev"]})
    assert rev.status_code == 200  # reviewers may work from a laptop
    # A token made on the server does not work from the Wi-Fi either.
    tok = sign_in(client, "ada", pw["ada"])
    assert client.get("/v1/studio/buildings", headers=tok).status_code == 200
    assert far.get("/v1/studio/buildings", headers=tok).status_code == 403


def test_failed_sign_ins_lock_the_user_and_the_address(studio):
    client, pw, _ = studio
    far = campus(client)
    for _ in range(5):
        r = far.post("/v1/studio/login", json={"user": "rev", "password": "wrong"})
        assert r.status_code == 401
    locked = far.post("/v1/studio/login", json={"user": "rev", "password": pw["rev"]})
    assert locked.status_code == 429 and int(locked.headers["retry-after"]) > 800
    # The user name is locked from every address, the address for every user.
    here = client.post("/v1/studio/login", json={"user": "rev", "password": pw["rev"]})
    assert here.status_code == 429
    other = far.post("/v1/studio/login", json={"user": "ada", "password": pw["ada"]})
    assert other.status_code == 429


def test_login_guard_window_and_lockout():
    from beliefnav_api.studio.accounts import LoginGuard
    from beliefnav_core.config import StudioConfig

    g = LoginGuard(
        StudioConfig(login_max_failures=3, login_window_s=60, login_lockout_s=120)
    )
    for t in (0, 10, 20):
        assert g.blocked_for("rev", "h", t) == 0
        g.failed("Rev", "h", t)
    assert g.blocked_for("rev", "other", 30) == 110  # by user name
    assert g.blocked_for("x", "h", 30) == 110  # by address
    assert g.blocked_for("rev", "other", 141) == 0  # lockout over
    g.failed("rev", "h", 200)  # older failures left the window
    assert g.blocked_for("rev", "h", 201) == 0
    g.succeeded("rev")
    assert g._fails.get(("user", "rev")) is None


def test_publish_takes_calibrators_of_the_same_reconstruction_or_refuses(studio):
    import shutil

    client, pw, maps = studio
    data = maps.root.parent
    tok = sign_in(client, "ada", pw["ada"])

    def publish_from(base):
        d = client.post(
            "/v1/studio/buildings/b/drafts", json={"base_version": base}, headers=tok
        ).json()
        return client.post(f"/v1/studio/drafts/{d['id']}/publish", headers=tok)

    v2 = publish_from(V1).json()["published_version"]
    # The base lost its calibrators; the current version (v2) shares its
    # reconstruction, so v3 takes v2's.
    shutil.rmtree(data / "localization" / V1)
    r = publish_from(V1)
    assert r.status_code == 200, r.text
    v3 = r.json()["published_version"]
    carried = json.loads(
        (data / "localization" / v3 / "calibrators" / "carried_from.json").read_text()
    )
    assert carried["map_version"] == v2 and carried["fitted_on"] == V1
    # No calibrated version of that reconstruction left: refused, nothing new.
    for v in (v2, v3):
        shutil.rmtree(data / "localization" / v)
    before = maps.versions("b")
    refused = publish_from(V1)
    assert refused.status_code == 409 and "refit" in refused.json()["detail"]
    assert maps.versions("b") == before and maps.current("b") == v3


def test_editing_roles_from_the_wifi_get_one_answer_and_cannot_lock_the_server(
    studio,
):
    client, pw, _ = studio
    far = campus(client)
    right = far.post("/v1/studio/login", json={"user": "ada", "password": pw["ada"]})
    wrong = far.post("/v1/studio/login", json={"user": "ada", "password": "guess"})
    # The same answer whatever the password: a guesser learns nothing.
    assert (right.status_code, right.json()) == (wrong.status_code, wrong.json())
    assert right.status_code == 403 and "on the server" in right.json()["detail"]
    for _ in range(3):
        far.post("/v1/studio/login", json={"user": "ada", "password": "guess"})
    locked = far.post("/v1/studio/login", json={"user": "ada", "password": pw["ada"]})
    assert locked.status_code == 429  # the address is locked after 5 tries
    # The account is not: the admin still signs in on the server itself.
    guard = client.app.state.studio.guard
    assert ("user", "ada") not in guard._fails
    here = client.post("/v1/studio/login", json={"user": "ada", "password": pw["ada"]})
    assert here.status_code == 200


def test_another_case_of_an_editor_name_cannot_lock_the_server(studio):
    client, pw, _ = studio
    far = campus(client)
    for _ in range(5):
        r = far.post("/v1/studio/login", json={"user": " ADA", "password": "guess"})
        assert r.status_code in (403, 429)
    assert ("user", "ada") not in client.app.state.studio.guard._fails
    here = client.post("/v1/studio/login", json={"user": "ada", "password": pw["ada"]})
    assert here.status_code == 200


def test_user_names_ignore_case_and_spaces(tmp_path):
    store = AccountStore(tmp_path / "accounts.json")
    pw = store.create("Ada", Role.ADMIN)
    with pytest.raises(ValueError, match="exists"):
        store.create("ada ", Role.REVIEWER)
    assert store.name_of(" ADA") == "Ada"
    got = store.sign_in("ada", pw)
    assert got is not None and got[1].user == "Ada"


def test_s12_proposals_merge_duplicates_and_accept_with_affordances(studio):
    client, pw, _ = studio
    tok = sign_in(client, "ada", pw["ada"])
    did = client.post("/v1/studio/buildings/b/drafts", json={}, headers=tok).json()[
        "id"
    ]
    store = client.app.state.studio.drafts
    new = [
        {
            "id": "poi_f5_9",
            "label": "water dispenser",
            "floor": 5,
            "xyz": [1.0, 1.0, 0.0],
            "n_views": 4,
            "score_max": 0.6,
            "score_mean": 0.5,
            "caption": "A water dispenser with two taps.",
            "affordances": ["drinking water"],
            "shows": True,
        },
        {
            "id": "poi_f5_10",
            "label": "cr 501",
            "floor": 5,
            "xyz": [4.5, 0.0, 0.0],
            "n_views": 2,
            "score_max": 0.3,
            "score_mean": 0.3,
        },
    ]
    summary = store.put_proposals(did, new, "ada", 1.5)
    assert summary == {"proposals": 2, "merged_as_duplicates": 1}
    props = {p["id"]: p for p in store.proposals(did)}
    assert props["poi_f5_10"]["merged_into"] == "s_n1"
    r = client.post(
        f"/v1/studio/drafts/{did}/proposals/poi_f5_9",
        json={"decision": "accept", "affordances": ["drinking water", "seating"]},
        headers=tok,
    )
    assert r.status_code == 200
    scene = store.product(did, "scene_graph")
    placed = next(n for n in scene.nodes if n.id == "s_poi_f5_9")
    assert placed.caption == "A water dispenser with two taps."
    assert placed.affordances == ["drinking water", "seating"]
    # Proposals are replaced only before any decision.
    with pytest.raises(ValueError):
        store.put_proposals(did, new, "ada", 1.5)


def test_an_accepted_proposal_never_reuses_a_place_id(studio):
    client, pw, _ = studio
    tok = sign_in(client, "ada", pw["ada"])
    did = client.post("/v1/studio/buildings/b/drafts", json={}, headers=tok).json()[
        "id"
    ]
    store = client.app.state.studio.drafts
    scene = store.product(did, "scene_graph")
    clash = scene.nodes[0].model_copy(update={"id": "s_poi_f5_0"})
    scene.nodes.append(clash)
    store.put_product(did, "scene_graph", scene.model_dump(mode="json"), "ada")
    r = client.post(
        f"/v1/studio/drafts/{did}/proposals/poi_f5_0",
        json={"decision": "accept"},
        headers=tok,
    )
    assert r.status_code == 200 and r.json()["scene_node"] == "s_poi_f5_0_1"
    ids = [n.id for n in store.product(did, "scene_graph").nodes]
    assert len(ids) == len(set(ids))


def test_feedback_report_for_every_role(studio, tmp_path):
    from beliefnav_api.feedback import FeedbackStore
    from beliefnav_core.schemas import api

    client, pw, _ = studio
    st = client.app.state.studio
    tok = sign_in(client, "rev", pw["rev"])
    url = "/v1/studio/buildings/b/feedback"
    assert client.get(url, headers=tok).status_code == 503
    st.feedback = FeedbackStore(tmp_path / "feedback")
    st.feedback.add(
        "b",
        api.FeedbackRequest(
            request_id="6f1c2d3e-4a5b-4c6d-8e7f-001122334455",
            map_version=V1,
            kind="ARRIVAL",
            place="s_n1",
            answer="DOES_NOT_WORK",
        ),
        datetime.now(UTC).date(),
    )
    r = client.get(url, headers=tok)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["map_version"] == V1
    assert body["places"][0]["name"] == "CR 501"
    assert client.get(url + "?map_version=b_v9-9", headers=tok).status_code == 404
    assert (
        client.get("/v1/studio/buildings/zz/feedback", headers=tok).status_code == 404
    )
    assert client.get(url).status_code == 401
