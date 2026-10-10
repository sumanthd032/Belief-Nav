import json

import pytest
from pydantic import ValidationError

from beliefnav_core import config as cfg
from beliefnav_core import experiment
from beliefnav_core.config import defaults


def test_canonical_text_format():
    """The exact form Kotlin's ConfigHash must reproduce."""
    text = cfg.canonical_text({"b": 1, "a": [0.5, True, None, "x"], "c": {"z": -2.0}})
    assert text == (
        '{"a":[f3fe0000000000000,true,null,"x"],"b":1,"c":{"z":fc000000000000000}}'
    )


def test_canonical_text_rejects_non_ascii_and_unknown_types():
    with pytest.raises(ValueError, match="ASCII"):
        cfg.canonical_text({"a": "café"})
    with pytest.raises(TypeError):
        cfg.canonical_text({"a": object()})


def test_hash_is_stable_and_sensitive():
    a, b = cfg.BeliefConfig(), cfg.BeliefConfig()
    assert a.config_hash() == b.config_hash()
    assert len(a.config_hash()) == 64
    changed = cfg.BeliefConfig(mixture=cfg.MixtureConfig(prune_weight=0.02))
    assert changed.config_hash() != a.config_hash()
    # An int-valued float stays a float: 4 and 4.0 give the same config.
    assert (
        cfg.FilterConfig(gravity_gate_deg=4).config_hash()
        == cfg.FilterConfig().config_hash()
    )


@pytest.mark.parametrize("name", sorted(cfg.COMPONENTS))
def test_json_round_trip(name, tmp_path):
    original = cfg.COMPONENTS[name]()
    path = tmp_path / f"{name}.json"
    original.save(path)
    loaded = cfg.COMPONENTS[name].load(path)
    assert loaded == original
    assert loaded.config_hash() == original.config_hash()


def test_configs_are_frozen_and_strict():
    c = cfg.RoutingConfig()
    with pytest.raises(ValidationError):
        c.prefix_min_length_m = 5.0
    with pytest.raises(ValidationError):
        cfg.RoutingConfig(prefix_min_lenght_m=5.0)


def test_spec_defaults():
    """Spot checks against docs/07."""
    b = cfg.BeliefConfig()
    assert b.filter.gravity_gate_deg == 4.0
    assert b.filter.mahalanobis_gate_prob == 0.999
    assert b.mixture.max_hypotheses == 6
    assert b.mixture.spawn_min_p_correct == 0.5
    assert cfg.ActiveConfig().heading_bins == 8
    assert len(cfg.ActiveConfig().yaw_actions_deg) == 8
    assert cfg.RoutingConfig().prefix_min_length_m == 4.0
    assert cfg.DecisionConfig().disambiguate_entropy_bits == 0.5
    assert cfg.NeedConfig().recall_top_n == 40
    assert cfg.LocalizationConfig().max_hypotheses == 5


def test_committed_defaults_file_is_current():
    committed = defaults.default_path().read_text(encoding="utf-8")
    assert committed == defaults.render(), (
        "fixtures/config/defaults.json is stale: "
        "run `uv run python -m beliefnav_core.config.defaults` in server/"
    )
    doc = json.loads(committed)
    assert set(doc["phone_components"]) <= set(doc["components"])


def test_run_manifest(tmp_path):
    configs = {"belief": cfg.BeliefConfig(), "routing": cfg.RoutingConfig()}
    manifest = experiment.run_manifest(
        "E-01-01", configs, command="pytest", extra={"map_version": "none"}
    )
    assert manifest["config_hashes"]["belief"] == configs["belief"].config_hash()
    assert len(manifest["git"]["commit"]) == 40
    assert manifest["map_version"] == "none"
    path = experiment.write_run_json(manifest, tmp_path)
    assert json.loads(path.read_text())["config_hash"] == manifest["config_hash"]
    with pytest.raises(ValueError):
        experiment.run_manifest("run-1", configs)
