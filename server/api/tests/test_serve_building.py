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
