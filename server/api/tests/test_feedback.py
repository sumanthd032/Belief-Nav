"""Visitor feedback and map change flags (S14.8, D-0221)."""

import json
import uuid
from datetime import UTC, date, datetime, timedelta

import jsonschema
import pytest
from fastapi.testclient import TestClient

from beliefnav_api.app import create_app
from beliefnav_api.feedback import FeedbackStore
from beliefnav_api.keys import HEADER, KeyStore
from beliefnav_core import mapstore
from beliefnav_core.config import FeedbackConfig
from beliefnav_core.paths import schemas_dir
from beliefnav_core.schemas import SCHEMA_VERSION, api
from beliefnav_core.schemas import maps as m

DAY = date(2026, 10, 27)
NOW = datetime(2026, 10, 27, 6, 0, tzinfo=UTC)
V1, V2 = "b_v1-00000000", "b_v2-11111111"


def schema():
    return json.loads(
        (schemas_dir() / "api/v1/FeedbackRequest.schema.json").read_text()
    )


def version(maps, v):
    head = {"schema_version": SCHEMA_VERSION, "map_version": v, "building_id": "b"}
    nodes = [
        m.NavNode(id="n0", floor=5, xyz=[0, 0, 0], kind="CORRIDOR"),
        m.NavNode(id="n1", floor=5, xyz=[4, 0, 0], kind="POI", scene_node="s_w"),
        m.NavNode(id="n2", floor=5, xyz=[6, 0, 0], kind="CORRIDOR"),
        m.NavNode(id="n3", floor=5, xyz=[20, 0, 0], kind="DOOR", scene_node="s_r"),
    ]
    places = [
        m.PublicPlace(
            scene_node="s_w", name="Drinking water", kind="POI", floor=5, nav_node="n1"
        ),
        m.PublicPlace(
            scene_node="s_r", name="CR 501", kind="ROOM", floor=5, nav_node="n3"
        ),
    ]
    files = {
        "nav_graph.json": mapstore.dump(
            m.NavGraph(**head, floors=[5], nodes=nodes, edges=[])
        ),
        "poi_public.json": mapstore.dump(m.PublicPlaceSet(**head, places=places)),
        "text_anchors.json": mapstore.dump(m.TextAnchorSet(**head, anchors=[])),
        "calibration_client.json": mapstore.dump(
            m.ClientCalibration(
                schema_version=SCHEMA_VERSION,
                map_version=v,
                calibrator_version="prior-v0",
                ocr_eps_read=0.05,
                ocr_eps_mis=0.01,
            )
        ),
    }
    man = m.MapManifest(
        **head, created_at=NOW, floors=[5], files={}, models={}, calibrators={}
    )
    maps.write("b", v, mapstore.render_bundle(files, "b", v, [5], NOW), {}, man)


@pytest.fixture
def setup(tmp_path):
    maps = mapstore.MapStore(tmp_path / "maps")
    version(maps, V1)
    version(maps, V2)  # written last: current
    keys = KeyStore(tmp_path / "keys.json")
    _, key = keys.issue("test-phone")
    app = create_app(clock=lambda: NOW, keys=keys)
    app.state.maps = maps
    app.state.feedback = FeedbackStore(tmp_path / "feedback")
    return TestClient(app, headers={HEADER: key}), app, tmp_path / "feedback" / "b"


def arrival(place="s_w", answer="DOES_NOT_WORK", v=V2, **extra):
    body = {
        "request_id": str(uuid.uuid4()),
        "map_version": v,
        "kind": "ARRIVAL",
        "place": place,
        "question_template": "PRESENT",
        "answer": answer,
        **extra,
    }
    return body


def survey(v=V2, **extra):
    body = {
        "request_id": str(uuid.uuid4()),
        "map_version": v,
        "kind": "SURVEY",
        "place": "s_r",
        "consent": True,
        "ease_rating": 4,
        "directions_rating": 5,
        "changes": ["NAME_OR_SIGN_WRONG"],
        "suggestion": "Signs at the lift would help.",
    }
    body.update(extra)
    return body


def test_answers_are_kept_by_day_without_the_device(setup):
    client, _, root = setup
    for body in (arrival(), survey()):
        jsonschema.validate(body, schema())
        r = client.post("/v1/feedback", json=body)
        assert r.status_code == 204, r.text
    lines = (root / "2026-10-27.jsonl").read_text().splitlines()
    recs = [json.loads(line) for line in lines]
    assert [r["kind"] for r in recs] == ["ARRIVAL", "SURVEY"]
    assert all(r["day"] == "2026-10-27" for r in recs)
    assert all("request_id" not in r for r in recs)
    assert "test-phone" not in "".join(lines) and "T06" not in "".join(lines)


@pytest.mark.parametrize(
    "body",
    [
        survey(consent=False),
        survey(ease_rating=None, directions_rating=None, changes=None, suggestion=None),
        survey(ease_rating=6),
        survey(changes=["PATH_BLOCKED", "PATH_BLOCKED"]),
        survey(changes=["ON_FIRE"]),
        survey(suggestion="x" * (FeedbackConfig().suggestion_max_chars + 1)),
        survey(answer="WORKS"),
        arrival(ease_rating=3),
        arrival(changes=[]),
        arrival(place=None),
        arrival(answer=None),
    ],
)
def test_malformed_feedback_is_refused(setup, body):
    client, _, root = setup
    assert client.post("/v1/feedback", json=body).status_code == 422
    assert not root.exists()


def test_feedback_checks_the_map_version_and_the_key(setup):
    client, app, _ = setup
    old = client.post("/v1/feedback", json=arrival(v=V1))
    assert old.status_code == 409
    assert old.json()["current_map_version"] == V2
    assert client.post("/v1/feedback", json=arrival(v="x_v1-1")).status_code == 404
    assert TestClient(app).post("/v1/feedback", json=arrival()).status_code == 401
    del app.state.feedback
    assert client.post("/v1/feedback", json=arrival()).status_code == 503


def test_flags_need_enough_failures(tmp_path):
    maps = mapstore.MapStore(tmp_path / "maps")
    version(maps, V2)
    fb = FeedbackStore(tmp_path / "feedback")
    add = lambda body: fb.add("b", api.FeedbackRequest(**body), DAY)  # noqa: E731
    for answer in ("DOES_NOT_WORK",) * 3 + ("WORKS",):
        add(arrival("s_w", answer))
    for _ in range(2):  # below place_min_failures
        add(arrival("s_r", "DOES_NOT_WORK"))
    add(survey())
    add(survey(ease_rating=5, directions_rating=None, changes=[], suggestion=None))
    add(survey(ease_rating=None, changes=None, suggestion=None))
    for i in range(30):  # at area_min_queries, half without a position
        fb.count_localization("b", V2, "n2", i % 2 == 0, DAY)
    for _ in range(29):  # every query failed, but too few to judge
        fb.count_localization("b", V2, "n1", False, DAY)

    rep = fb.report(maps, "b", None, DAY)
    assert rep.map_version == V2 and rep.since == "2026-07-30"
    water, room = rep.places
    assert (water.name, water.floor, water.works, water.does_not_work) == (
        "Drinking water",
        5,
        1,
        3,
    )
    assert water.flagged and not room.flagged and room.name == "CR 501"
    near, lone = rep.areas
    assert near.name == "near Drinking water" and near.flagged
    assert (near.queries, near.failures) == (30, 15)
    assert lone.name == "Drinking water" and not lone.flagged
    assert rep.survey.answers == 3 and rep.survey.ease_rating_mean == 4.5
    assert rep.survey.ease_ratings == [0, 0, 0, 1, 1]
    assert rep.survey.directions_ratings == [0, 0, 0, 0, 2]
    assert rep.survey.changes[api.BuildingChange.NAME_OR_SIGN_WRONG] == 1
    assert rep.survey.changes[api.BuildingChange.PATH_BLOCKED] == 0
    assert rep.survey.unchanged == 1
    [s] = rep.reports
    assert s.place_name == "CR 501" and s.suggestion.startswith("Signs")
    assert s.changes == [api.BuildingChange.NAME_OR_SIGN_WRONG]


def test_each_map_version_has_its_own_flags(tmp_path):
    maps = mapstore.MapStore(tmp_path / "maps")
    version(maps, V1)
    version(maps, V2)
    fb = FeedbackStore(tmp_path / "feedback")
    fb.add("b", api.FeedbackRequest(**arrival(v=V1)), DAY)
    assert fb.report(maps, "b", None, DAY).places == []
    old = fb.report(maps, "b", V1, DAY)
    assert [p.place for p in old.places] == ["s_w"]
    assert old.versions == [V1]


def test_records_older_than_the_retention_are_deleted(tmp_path):
    maps = mapstore.MapStore(tmp_path / "maps")
    version(maps, V2)
    root = tmp_path / "feedback"
    fb = FeedbackStore(root)
    days = FeedbackConfig().retention_days
    old, kept = DAY - timedelta(days=days), DAY - timedelta(days=days - 1)
    for d in (old, kept):
        fb.add("b", api.FeedbackRequest(**arrival()), d)
        fb.count_localization("b", V2, "n2", False, d)
    fb.add("b", api.FeedbackRequest(**arrival()), DAY)
    names = sorted(p.name for p in (root / "b").iterdir())
    assert names == [
        f"{kept}.jsonl",
        f"{DAY}.jsonl",
        f"loc_{kept}.json",
    ]
    rep = fb.report(maps, "b", None, DAY)
    assert rep.places[0].does_not_work == 2
    assert rep.areas[0].queries == 1
