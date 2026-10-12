import json
import stat

import pytest
from fastapi.testclient import TestClient

from beliefnav_api.keys import HEADER, KeyStore


def need_body(service):
    return {
        "request_id": "8a3f2a52-6f1c-4d2b-9a57-1f2d3c4b5a69",
        "session_id": "s1",
        "map_version": service.map_version,
        "text": "Where is the xerox?",
        "time_local": "2026-10-13T10:00:00+05:30",
        "belief": [{"place_node": "F5-C-03", "floor": 5, "weight": 1.0}],
    }


@pytest.fixture
def bare(app):
    """A client that sends no key unless a test adds one."""
    return TestClient(app)


def test_health_needs_no_key(bare):
    assert bare.get("/healthz").status_code == 200


def test_missing_key_is_refused(bare, service):
    r = bare.post("/v1/need", json=need_body(service))
    assert r.status_code == 401


def test_wrong_key_is_refused(bare, service, keys):
    _, key = keys
    wrong = key[:-4] + ("AAAA" if not key.endswith("AAAA") else "BBBB")
    for bad in (wrong, "bn_00000000_x", "not-a-key", ""):
        r = bare.post("/v1/need", json=need_body(service), headers={HEADER: bad})
        assert r.status_code == 401, bad


def test_valid_key_is_accepted(bare, service, keys):
    r = bare.post("/v1/need", json=need_body(service), headers={HEADER: keys[1]})
    assert r.status_code == 200


def test_revoked_key_is_refused_without_a_restart(bare, service, keys):
    store, _ = keys
    entry, key = store.issue("lost-phone")
    headers = {HEADER: key}
    assert (
        bare.post("/v1/need", json=need_body(service), headers=headers).status_code
        == 200
    )
    store.revoke(entry.key_id)
    assert (
        bare.post("/v1/need", json=need_body(service), headers=headers).status_code
        == 401
    )


def test_verify_refuses_before_reading_the_upload(bare, service):
    files = {"image": ("f.jpg", b"\xff\xd8" + b"0" * 1000, "image/jpeg")}
    r = bare.post("/v1/verify", data={"meta": "{}"}, files=files)
    assert r.status_code == 401


def test_docs_need_a_key(bare):
    assert bare.get("/openapi.json").status_code == 401


def test_without_a_key_store_every_route_but_health_is_closed(service):
    from beliefnav_api.app import create_app

    c = TestClient(create_app())
    assert c.get("/healthz").status_code == 200
    assert c.post("/v1/need", json=need_body(service)).status_code == 503


def test_store_keeps_only_hashes_and_owner_only_mode(tmp_path):
    store = KeyStore(tmp_path / "keys.json")
    entry, key = store.issue("phone")
    text = (tmp_path / "keys.json").read_text()
    secret = key.split("_", 2)[2]
    assert secret not in text and entry.secret_sha256 in text
    assert stat.S_IMODE((tmp_path / "keys.json").stat().st_mode) == 0o600
    assert store.check(key) == entry
    assert json.loads(text)["keys"][0]["device"] == "phone"


def test_revoke_unknown_key_raises(tmp_path):
    with pytest.raises(KeyError):
        KeyStore(tmp_path / "keys.json").revoke("deadbeef")


def test_missing_file_means_no_valid_keys(tmp_path):
    assert KeyStore(tmp_path / "none.json").check("bn_00000000_secret") is None
