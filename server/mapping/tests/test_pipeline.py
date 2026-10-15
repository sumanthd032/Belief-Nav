import json

import pytest

from beliefnav_core.config import ValidatorConfig
from beliefnav_map import cli, synthetic
from beliefnav_map.pipeline import Pipeline, Stage


class Calls:
    def __init__(self):
        self.n = {}

    def stage(self, name):
        def run(ctx, cfg, out):
            self.n[name] = self.n.get(name, 0) + 1
            (out / "x.txt").write_text(name)
            up = {d: ctx.results[d]["value"] for d in ctx.results}
            return {"value": len(up) + 1, "summary": f"{name} ok"}

        return run


def toy(calls, cfg_b=None, version_c=1):
    return Pipeline(
        [
            Stage("a", calls.stage("a"), ValidatorConfig()),
            Stage("b", calls.stage("b"), cfg_b or ValidatorConfig(), deps=("a",)),
            Stage(
                "c", calls.stage("c"), ValidatorConfig(), deps=("b",), version=version_c
            ),
        ]
    )


@pytest.fixture
def sess(tmp_path):
    return [synthetic.write(tmp_path / "s", synthetic.Spec())]


def test_second_run_is_all_cached(tmp_path, sess):
    calls = Calls()
    toy(calls).run(tmp_path / "run", sess)
    out = toy(calls).run(tmp_path / "run", sess)
    assert [o.status for o in out] == ["cached"] * 3
    assert calls.n == {"a": 1, "b": 1, "c": 1}


def test_config_change_reruns_that_stage_and_downstream(tmp_path, sess):
    calls = Calls()
    toy(calls).run(tmp_path / "run", sess)
    out = toy(calls, cfg_b=ValidatorConfig(drop_factor=2.0)).run(tmp_path / "run", sess)
    assert [o.status for o in out] == ["cached", "ran", "ran"]


def test_code_version_reruns_the_stage(tmp_path, sess):
    calls = Calls()
    toy(calls).run(tmp_path / "run", sess)
    out = toy(calls, version_c=2).run(tmp_path / "run", sess)
    assert [o.status for o in out] == ["cached", "cached", "ran"]


def test_changed_session_reruns_everything(tmp_path, sess):
    calls = Calls()
    toy(calls).run(tmp_path / "run", sess)
    with (sess[0] / "frames.jsonl").open("a") as fh:
        fh.write("")
    (sess[0] / "annotations.jsonl").write_text("")
    (sess[0] / "images" / "extra.jpg").write_bytes(b"x")
    out = toy(calls).run(tmp_path / "run", sess)
    assert [o.status for o in out] == ["ran"] * 3


def test_until_and_force(tmp_path, sess):
    calls = Calls()
    out = toy(calls).run(tmp_path / "run", sess, until="b")
    assert [o.name for o in out] == ["a", "b"]
    out = toy(calls).run(tmp_path / "run", sess, force=("a",))
    # Forcing a stage reruns it; its fingerprint is unchanged, so b stays cached.
    assert [o.status for o in out] == ["ran", "cached", "ran"]


def test_failure_is_reported_and_raised(tmp_path, sess):
    def boom(ctx, cfg, out):
        raise ValueError("bad input")

    p = Pipeline([Stage("a", boom, ValidatorConfig())])
    with pytest.raises(ValueError):
        p.run(tmp_path / "run", sess)
    assert "bad input" in (tmp_path / "run" / "report.md").read_text()
    assert not (tmp_path / "run" / "stages" / "a" / "done.json").exists()


def test_dependencies_must_run_first():
    with pytest.raises(ValueError):
        Pipeline([Stage("b", lambda *a: {}, ValidatorConfig(), deps=("a",))])


def test_cli_run_writes_manifest_report_and_validation(tmp_path, sess, capsys):
    run_dir = tmp_path / "run"
    args = ["run", str(sess[0]), "--out", str(run_dir), "--until", "validate"]
    assert cli.main(args) == 0
    manifest = json.loads((run_dir / "run.json").read_text())
    assert manifest["sessions"][0]["fingerprint"]
    assert "validate" in manifest["config_hashes"]
    assert "| validate | ran |" in (run_dir / "report.md").read_text()
    assert list((run_dir / "stages" / "validate").glob("validate_*.html"))
    assert cli.main(args) == 0
    assert "cached" in capsys.readouterr().out
    assert cli.main(["status", str(run_dir)]) == 0


def test_config_overrides_are_validated():
    import pydantic

    from beliefnav_map.stages import default_stages, override

    stages = override(
        default_stages(),
        {"pairs": {"prior_max_distance_m": 0.0}, "matches": {"vio_gate": False}},
    )
    by = {s.name: s.config for s in stages}
    assert by["pairs"].prior_max_distance_m == 0.0
    assert by["pairs"].retrieval_top_k == 15  # untouched fields keep defaults
    assert by["matches"].vio_gate is False
    with pytest.raises(ValueError, match="unknown stages"):
        override(default_stages(), {"pair": {}})
    with pytest.raises(pydantic.ValidationError):
        override(default_stages(), {"pairs": {"no_such_field": 1}})
