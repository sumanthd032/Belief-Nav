import json
import uuid
from datetime import datetime

import jsonschema
import pytest
from starlette import formparsers

from beliefnav_api import openapi
from beliefnav_api.app import create_app
from beliefnav_core.config import ApiConfig
from beliefnav_core.paths import schemas_dir
from beliefnav_sim.need_world import IST

TUESDAY_10 = datetime(2026, 10, 13, 10, 0, tzinfo=IST).isoformat()
SATURDAY_17 = datetime(2026, 10, 17, 17, 0, tzinfo=IST).isoformat()


def schema(name):
    return json.loads((schemas_dir() / f"api/v1/{name}.schema.json").read_text())


def need(service, text, time_local=TUESDAY_10, **extra):
    body = {
        "request_id": str(uuid.uuid4()),
        "session_id": "s1",
        "map_version": service.map_version,
        "text": text,
        "time_local": time_local,
        "belief": [{"place_node": "F5-C-03", "floor": 5, "weight": 1.0}],
    }
    body.update(extra)
    jsonschema.validate(body, schema("NeedRequest"))
    return body


def test_openapi_document_is_current():
    committed = openapi.path().read_text(encoding="utf-8")
    assert committed == openapi.rendered(), (
        "run: uv run python -m beliefnav_api.openapi"
    )
    doc = json.loads(committed)
    assert {"/v1/need", "/v1/verify", "/healthz"} <= set(doc["paths"])


def test_health_reports_map_and_prompt_versions(client, service):
    r = client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    jsonschema.validate(body, schema("HealthResponse"))
    assert body["status"] == "OK"
    assert body["map_versions"] == {service.nav.building_id: service.map_version}
    assert "prompt_score_v1" in body["model_hashes"]


def test_health_without_services_is_degraded():
    r = create_app()
    from fastapi.testclient import TestClient

    body = TestClient(r).get("/healthz").json()
    assert body["status"] == "DEGRADED"


def test_need_returns_a_set_and_a_plan(client, service):
    r = client.post("/v1/need", json=need(service, "Where is the xerox?"))
    assert r.status_code == 200
    body = r.json()
    jsonschema.validate(body, schema("NeedResponse"))
    assert body["status"] == "OK"
    in_set = set(body["conformal"]["set"])
    assert set(body["plan"]["order"]) <= in_set
    assert body["plan"]["fallback"] == "F5-R-OFFICE"
    for c in body["candidates"]:
        assert c["explanation"].startswith(c["name"])
        assert 0.0 <= c["p_satisfy"] <= 1.0


def test_need_without_a_position_leaves_distances_out(client, service):
    known = client.post("/v1/need", json=need(service, "Where is the xerox?")).json()
    r = client.post("/v1/need", json=need(service, "Where is the xerox?", belief=[]))
    assert r.status_code == 200
    body = r.json()
    jsonschema.validate(body, schema("NeedResponse"))
    assert body["status"] == "OK"
    assert set(body["plan"]["order"]) <= set(body["conformal"]["set"])
    assert any(c["dist_m"] > 0.0 for c in known["candidates"])
    for c in body["candidates"]:
        assert c["dist_m"] == 0.0
        assert " m away" not in c["explanation"]


def test_tried_places_are_left_out_of_the_plan(client, service):
    first = client.post("/v1/need", json=need(service, "Where is the xerox?")).json()
    order = first["plan"]["order"]
    body = client.post(
        "/v1/need", json=need(service, "Where is the xerox?", tried=order[:1])
    ).json()
    assert order[0] not in body["plan"]["order"]
    assert order[0] not in {c["scene_node"] for c in body["candidates"]}
    every = client.post(
        "/v1/need", json=need(service, "Where is the xerox?", tried=order)
    ).json()
    assert every["status"] == "EMPTY"
    assert every["plan"]["fallback"] == "F5-R-OFFICE"


def test_named_place_is_a_lookup(client, service):
    body = client.post("/v1/need", json=need(service, "Take me to CR 504")).json()
    jsonschema.validate(body, schema("NeedResponse"))
    assert body["status"] == "OK"
    assert "conformal" not in body
    assert body["plan"]["order"][0] == "F5-R-CR504"


def test_large_sets_ask_one_question(client, service):
    first = client.post(
        "/v1/need", json=need(service, "Which classroom is free now?", SATURDAY_17)
    ).json()
    jsonschema.validate(first, schema("NeedResponse"))
    assert first["status"] == "CLARIFY"
    assert 2 <= len(first["options"]) <= 4
    answer = first["options"][0]
    second = client.post(
        "/v1/need",
        json=need(
            service,
            "Which classroom is free now?",
            SATURDAY_17,
            clarification_answer=answer,
        ),
    ).json()
    jsonschema.validate(second, schema("NeedResponse"))
    assert second["status"] == "OK"
    assert len(second["plan"]["order"]) < len(first["candidates"])


def test_wrong_answer_and_unknown_place_are_rejected(client, service):
    r = client.post(
        "/v1/need",
        json=need(
            service,
            "Which classroom is free now?",
            SATURDAY_17,
            clarification_answer="The moon",
        ),
    )
    assert r.status_code == 422
    body = need(service, "I am thirsty")
    body["belief"] = [{"place_node": "NOWHERE", "floor": 5, "weight": 1.0}]
    assert client.post("/v1/need", json=body).status_code == 422


def test_map_version_mismatch_is_409(client, service):
    body = need(service, "I am thirsty")
    body["map_version"] = "old-version"
    r = client.post("/v1/need", json=body)
    assert r.status_code == 409
    jsonschema.validate(r.json(), schema("MapVersionConflict"))
    assert r.json()["current_map_version"] == service.map_version


def meta(service, ocr, node="F4-O-COPY", **extra):
    m = {
        "request_id": str(uuid.uuid4()),
        "map_version": service.map_version,
        "scene_node": node,
        "question_template": "OPEN",
        "ocr": [{"text": t, "conf": 0.9, "box": [0, 0, 10, 10]} for t in ocr],
    }
    m.update(extra)
    jsonschema.validate(m, schema("VerifyMeta"))
    return json.dumps(m)


JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def test_verify_reads_closed_signs_and_updates_availability(client, service):
    before = client.post("/v1/need", json=need(service, "Where is the xerox?")).json()
    r = client.post(
        "/v1/verify",
        data={"meta": meta(service, ["COUNTER CLOSED"])},
        files={"image": ("f.jpg", JPEG, "image/jpeg")},
    )
    assert r.status_code == 200
    body = r.json()
    jsonschema.validate(body, schema("VerifyResponse"))
    assert body["answer"] == "NO"
    after = client.post("/v1/need", json=need(service, "Where is the xerox?")).json()
    service.pipe.cache.clear()

    def p_copy(resp):
        return next(
            (
                c["a_avail"]
                for c in resp["candidates"]
                if c["scene_node"] == "F4-O-COPY"
            ),
            0.0,
        )

    assert p_copy(after) < p_copy(before)


@pytest.mark.parametrize(
    ("ocr", "answer", "step"),
    [(["OPEN"], "YES", "ARRIVED"), (["Room 504"], "UNSURE", "ASK")],
)
def test_verify_answers(client, service, ocr, answer, step):
    r = client.post(
        "/v1/verify",
        data={"meta": meta(service, ocr)},
        files={"image": ("f.jpg", JPEG, "image/jpeg")},
    )
    service.pipe.cache.clear()
    assert r.json()["answer"] == answer
    assert r.json()["next"] == step


@pytest.mark.parametrize(("prior", "step"), [(0.05, "NEXT"), (0.995, "ASK")])
def test_a_no_fails_the_place_unless_doubt_remains(client, service, prior, step):
    r = client.post(
        "/v1/verify",
        data={"meta": meta(service, ["CLOSED"], prior=prior)},
        files={"image": ("f.jpg", JPEG, "image/jpeg")},
    )
    service.pipe.cache.clear()
    body = r.json()
    jsonschema.validate(body, schema("VerifyResponse"))
    assert body["answer"] == "NO"
    assert body["next"] == step
    calib = service.fitted.verifier
    assert body["p_after"] == pytest.approx(calib.posterior(prior, said_yes=False))


def test_verify_rejects_bad_input(client, service):
    png = b"\x89PNG\r\n\x1a\n"
    r = client.post(
        "/v1/verify",
        data={"meta": meta(service, [])},
        files={"image": ("f.png", png, "image/png")},
    )
    assert r.status_code == 422
    r = client.post(
        "/v1/verify",
        data={"meta": meta(service, [], map_version="old")},
        files={"image": ("f.jpg", JPEG, "image/jpeg")},
    )
    assert r.status_code == 409
    r = client.post(
        "/v1/verify",
        data={"meta": "{}"},
        files={"image": ("f.jpg", JPEG, "image/jpeg")},
    )
    assert r.status_code == 422


def test_verify_images_stay_in_memory(client, service, monkeypatch):
    # Above Starlette's default 1 MB spool and below the API's cap.
    big = JPEG + b"\x00" * 1_500_000
    rolled = []

    class Spool(formparsers.SpooledTemporaryFile):
        def rollover(self):
            rolled.append(True)
            super().rollover()

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", Spool)
    r = client.post(
        "/v1/verify",
        data={"meta": meta(service, ["OPEN"])},
        files={"image": ("f.jpg", big, "image/jpeg")},
    )
    service.pipe.cache.clear()
    assert r.status_code == 200
    assert not rolled


def test_verify_refuses_oversized_and_unsized_uploads(client, service):
    cap = ApiConfig().max_upload_bytes
    r = client.post(
        "/v1/verify",
        data={"meta": meta(service, [])},
        files={"image": ("f.jpg", JPEG + b"\x00" * cap, "image/jpeg")},
    )
    assert r.status_code == 413

    def chunks():
        yield b"--x\r\n"

    r = client.post(
        "/v1/verify",
        content=chunks(),
        headers={"content-type": "multipart/form-data; boundary=x"},
    )
    assert r.status_code == 411


def test_nothing_open_routes_to_the_help_desk(client, service):
    late = datetime(2026, 10, 18, 22, 0, tzinfo=IST).isoformat()
    body = client.post(
        "/v1/need", json=need(service, "Where is the xerox?", late, alpha=0.2)
    ).json()
    jsonschema.validate(body, schema("NeedResponse"))
    assert body["status"] == "EMPTY"
    assert body["plan"]["order"] == []
    assert body["plan"]["fallback"] == "F5-R-OFFICE"


def small_bundle(version):
    from datetime import UTC
    from datetime import datetime as dt

    from beliefnav_core import mapstore
    from beliefnav_core.schemas import SCHEMA_VERSION
    from beliefnav_core.schemas import maps as m

    head = {"schema_version": SCHEMA_VERSION, "map_version": version}
    files = {
        "nav_graph.json": mapstore.dump(
            m.NavGraph(**head, building_id="b", floors=[5], nodes=[], edges=[])
        ),
        "text_anchors.json": mapstore.dump(
            m.TextAnchorSet(**head, building_id="b", anchors=[])
        ),
        "calibration_client.json": mapstore.dump(
            m.ClientCalibration(
                **head,
                calibrator_version="prior-v0",
                ocr_eps_read=0.05,
                ocr_eps_mis=0.01,
            )
        ),
    }
    when = dt(2026, 10, 16, tzinfo=UTC)
    man = m.MapManifest(
        **head, building_id="b", created_at=when, floors=[5], files={}, models={},
        calibrators={},
    )  # fmt: skip
    return mapstore.render_bundle(files, "b", version, [5], when), man


@pytest.fixture
def store_client(app, client, tmp_path):
    from beliefnav_core import mapstore

    store = mapstore.MapStore(tmp_path / "maps")
    v = "b_v1-00000000"
    bundle, man = small_bundle(v)
    store.write("b", v, bundle, {}, man)
    app.state.maps = store
    yield client, store, v
    del app.state.maps


def test_building_info_and_bundle_download(store_client):
    from beliefnav_core import mapstore

    client, _, v = store_client
    r = client.get("/v1/buildings/b")
    assert r.status_code == 200
    jsonschema.validate(r.json(), schema("BuildingInfo"))
    assert r.json()["map_version"] == v
    r2 = client.get("/v1/buildings/b/bundle")
    assert r2.status_code == 200
    assert r2.headers["content-type"] == "application/zip"
    assert mapstore.sha256(r2.content) == r.json()["bundle_sha256"]
    assert mapstore.validate_bundle(mapstore.unzip_bundle(r2.content)) == []


def test_unknown_building_and_stale_version(store_client):
    client, _, v = store_client
    assert client.get("/v1/buildings/zz").status_code == 404
    assert client.get("/v1/buildings/zz/bundle").status_code == 404
    r = client.get("/v1/buildings/b/bundle", params={"map_version": "b_v0-1"})
    assert r.status_code == 409
    assert r.json()["current_map_version"] == v


def test_location_codes_resolve_to_buildings(store_client):
    from beliefnav_core import mapstore

    client, store, _ = store_client
    assert store.set_code("pj-bmsc", "b", "PJ block, BMSCE") == "PJBMSC"
    r = client.get("/v1/codes/pj bmsc")
    assert r.status_code == 200
    jsonschema.validate(r.json(), schema("LocationCode"))
    assert r.json() == {"code": "PJBMSC", "building_id": "b", "name": "PJ block, BMSCE"}
    assert client.get("/v1/codes/NOPE99").status_code == 404
    assert client.get("/v1/codes/x").status_code == 404
    store.retire_code("PJBMSC")
    assert client.get("/v1/codes/PJBMSC").status_code == 404
    with pytest.raises(FileNotFoundError):
        store.set_code("ZZ99", "zz", "No such building")
    with pytest.raises(ValueError):
        store.set_code("a!", "b", "Bad code")
    assert mapstore.normalize_code(" ab-12 ") == "AB12"


def test_buildings_need_a_key(app, store_client):
    from fastapi.testclient import TestClient

    assert TestClient(app).get("/v1/buildings/b").status_code == 401
    assert TestClient(app).get("/v1/codes/PJBMSC").status_code == 401
