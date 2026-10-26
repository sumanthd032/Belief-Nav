import json
import shutil

from beliefnav_api import serve
from beliefnav_core.paths import fixtures_dir


def test_the_need_service_takes_the_current_map_and_its_rules(tmp_path, monkeypatch):
    src = fixtures_dir() / "buildings/pj_sim_worst"
    version = json.loads((src / "scene_graph.json").read_text())["map_version"]
    bdir = tmp_path / "maps/pj_sim_worst"
    shutil.copytree(src, bdir / version / "bundle")
    rules = tmp_path / "rules"
    rules.mkdir()
    doc = {"building_id": "pj_sim_worst", "help_desk": "F4-R-CR401", "rules": []}
    (rules / "pj_sim_worst.json").write_text(json.dumps(doc))
    monkeypatch.setattr(serve, "data_root", lambda: tmp_path)
    cfg = serve.ServeConfig(need_building="pj_sim_worst")
    # No current version yet: the simulated world.
    assert serve.served_building(cfg, rules) is None
    (bdir / "current").write_text(version)
    scene, nav, help_desk = serve.served_building(cfg, rules)
    assert scene.map_version == nav.map_version == version
    assert help_desk == "F4-R-CR401"
    assert serve.served_building(cfg, tmp_path / "none") is None


def test_building_thresholds_replace_the_simulated_ones(tmp_path, monkeypatch):
    import pytest

    from beliefnav_need.conformal import MondrianThresholds

    monkeypatch.setattr(serve, "data_root", lambda: tmp_path)
    cfg = serve.ServeConfig(need_building="pj_sim_worst")
    assert serve.building_thresholds(cfg) is None
    th = {
        a: MondrianThresholds(a, 0.1, {}, {"basic": 30}, 1.0 + a, ("basic",))
        for a in cfg.alphas
    }
    doc = {
        "building_id": "pj_sim_worst",
        "map_version": "v-test",
        "exp_id": "E-test",
        "lam": cfg.lam,
        "thresholds": {str(a): t.to_dict() for a, t in th.items()},
    }
    path = serve.thresholds_path(cfg)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(doc))
    got, meta = serve.building_thresholds(cfg)
    assert got == th
    assert meta["map_version"] == "v-test" and "thresholds" not in meta
    path.write_text(json.dumps({**doc, "lam": cfg.lam + 0.25}))
    with pytest.raises(ValueError, match="lambda"):
        serve.building_thresholds(cfg)
    doc["thresholds"].pop("0.2")
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="alpha"):
        serve.building_thresholds(cfg)
