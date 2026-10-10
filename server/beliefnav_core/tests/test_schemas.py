import copy
import json

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from beliefnav_core.paths import fixtures_dir, schemas_dir
from beliefnav_core.schemas import REGISTRY, api, belief, eventlog, export, maps
from beliefnav_core.schemas.examples import EVENT_LOG, EXAMPLES

PAYLOADS = fixtures_dir() / "payloads"
INDEX = json.loads((PAYLOADS / "index.json").read_text(encoding="utf-8"))


def _validator(family: str, model: str) -> Draft202012Validator:
    path = export.schema_path(schemas_dir(), family, model)
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def test_committed_schemas_are_current():
    for path, text in export.rendered_schemas(schemas_dir()).items():
        assert path.read_text(encoding="utf-8") == text, (
            f"{path} is stale: run `uv run python -m beliefnav_core.schemas.export`"
        )


def test_committed_payloads_are_current():
    for path, text in export.rendered_payloads(PAYLOADS).items():
        assert path.read_text(encoding="utf-8") == text, (
            f"{path} is stale: run `uv run python -m beliefnav_core.schemas.export`"
        )


def test_every_model_has_an_example():
    covered = {(p["family"], p["model"]) for p in INDEX["payloads"]}
    registered = {(f, m) for f, models in REGISTRY.items() for m in models}
    assert covered == registered


@pytest.mark.parametrize(
    "entry",
    [p for p in INDEX["payloads"] if p["file"].endswith(".json")],
    ids=lambda p: p["file"],
)
def test_payload_matches_schema_and_round_trips(entry):
    data = json.loads((PAYLOADS / entry["file"]).read_text(encoding="utf-8"))
    _validator(entry["family"], entry["model"]).validate(data)
    model = REGISTRY[entry["family"]][entry["model"]]
    assert model.model_validate(data).to_json_dict() == data


def test_event_log_matches_schema_and_round_trips(tmp_path):
    validator = _validator("eventlog", "Event")
    path = PAYLOADS / "eventlog" / "session.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        validator.validate(json.loads(line))
    events = eventlog.read_event_log(path)
    assert {e.type for e in events} == {
        typ.model_fields["type"].default for typ in _event_types()
    }, "the example log holds one of each event type"
    out = tmp_path / "copy.jsonl"
    eventlog.write_event_log(out, events)
    assert out.read_text(encoding="utf-8") == path.read_text(encoding="utf-8")


def _event_types():
    return [
        eventlog.SessionStart,
        eventlog.ClockPairEvent,
        eventlog.ArPose,
        eventlog.TrackingChange,
        eventlog.LocalizeSent,
        eventlog.LocalizeResult,
        eventlog.OcrResult,
        eventlog.WifiScan,
        eventlog.MotionEvent,
        eventlog.UserAction,
        eventlog.NeedPlanEvent,
        eventlog.VerifyOutcome,
        eventlog.BeliefUpdate,
        eventlog.DecisionEvent,
        eventlog.GroundTruth,
        eventlog.SessionEnd,
    ]


def test_event_log_order_rules():
    start, *rest = EVENT_LOG
    with pytest.raises(eventlog.EventLogError, match="starts with"):
        eventlog.check_events(rest)
    late = rest[0].model_copy(update={"t_ns": start.t_ns - 1})
    with pytest.raises(eventlog.EventLogError, match="decreases"):
        eventlog.check_events([start, late])


def _example(family, model, name):
    return EXAMPLES[(family, model, name)].to_json_dict()


def test_unknown_fields_are_rejected():
    data = _example("api", "VerifyResponse", "yes")
    data["confidence"] = 0.5
    with pytest.raises(ValidationError):
        api.VerifyResponse.model_validate(data)


def test_localize_response_rules():
    data = _example("api", "LocalizeResponse", "two_floors")
    reversed_data = copy.deepcopy(data)
    reversed_data["hypotheses"].reverse()
    with pytest.raises(ValidationError, match="sorted"):
        api.LocalizeResponse.model_validate(reversed_data)
    too_many = copy.deepcopy(data)
    too_many["hypotheses"] = [data["hypotheses"][0]] * 6
    with pytest.raises(ValidationError):
        api.LocalizeResponse.model_validate(too_many)
    empty = copy.deepcopy(data)
    empty["hypotheses"] = []
    with pytest.raises(ValidationError, match="reason"):
        api.LocalizeResponse.model_validate(empty)


def test_need_response_rules():
    data = _example("api", "NeedResponse", "ok")
    del data["plan"]
    with pytest.raises(ValidationError, match="plan"):
        api.NeedResponse.model_validate(data)


def test_belief_summary_rules():
    data = _example("belief", "BeliefSummary", "ambiguous")
    data["committed"] = True
    with pytest.raises(ValidationError, match="committed"):
        belief.BeliefSummary.model_validate(data)
    data = _example("belief", "BeliefSummary", "ambiguous")
    data["hypotheses"] = data["hypotheses"] * 4
    with pytest.raises(ValidationError):
        belief.BeliefSummary.model_validate(data)


def test_nav_graph_rules():
    data = _example("map", "NavGraph", "stairs")
    data["edges"][0]["v"] = "nowhere"
    with pytest.raises(ValidationError, match="missing node"):
        maps.NavGraph.model_validate(data)
    data = _example("map", "NavGraph", "stairs")
    data["edges"][0]["floor_change"] = 2
    with pytest.raises(ValidationError, match="floor_change"):
        maps.NavGraph.model_validate(data)


def test_view_signature_shapes():
    data = _example("map", "ViewSignatureSet", "two_bins")
    data["signatures"][0]["descriptor"].append(1)
    with pytest.raises(ValidationError, match="descriptor_dim"):
        maps.ViewSignatureSet.model_validate(data)
