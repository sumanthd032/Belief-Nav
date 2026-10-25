import json
from datetime import UTC, datetime

import numpy as np
from PIL import Image

from beliefnav_core.schemas import maps as m
from beliefnav_eval.verify_calib import VerifyCalibConfig, labelled_frames, run
from beliefnav_need.vlm_verify import VerifierFit


def session(root, sid, answers, rng):
    d = root / f"session_{sid}"
    (d / "images").mkdir(parents=True)
    (d / "session.json").write_text(json.dumps({"session_id": sid}))
    frames, ann = [], []
    for k, (ans, q) in enumerate(answers):
        t = (k + 1) * 1_000_000_000
        Image.new("RGB", (64, 36)).save(d / "images" / f"{t}.jpg")
        frames.append({"t_ns": t, "image": f"{t}.jpg"})
        frames.append({"t_ns": t + 500_000_000, "image": None})
        ann.append(
            {
                "t_ns": t + 100_000_000,
                "kind": "VERIFY",
                "place": "p",
                "question": q,
                "answer": ans,
            }
        )
    ann.append(
        {
            "t_ns": 99 * 10**9,
            "kind": "VERIFY",
            "place": "p",
            "question": "OPEN",
            "answer": True,
        }
    )
    (d / "frames.jsonl").write_text("".join(json.dumps(f) + "\n" for f in frames))
    (d / "annotations.jsonl").write_text("".join(json.dumps(a) + "\n" for a in ann))
    return d


class Scorer:
    """Log-odds that lean towards the true answer, in tap order."""

    def __init__(self, truth, rng):
        self.lo = iter(np.where(truth, 1.5, -1.5) + rng.normal(0.0, 1.0, len(truth)))

    def logodds(self, jpeg, place, question):
        return float(next(self.lo))


def test_frames_need_an_image_near_the_tap(tmp_path):
    d = session(tmp_path, "s1", [(True, "OPEN"), (False, "OPEN")], None)
    rows = labelled_frames(d, VerifyCalibConfig())
    # The tap at 99 s has no frame within 0.5 s.
    assert [r["answer"] for r in rows] == [True, False]


def test_the_fit_is_written_with_held_out_metrics(tmp_path):
    rng = np.random.default_rng(3)
    sessions, truth = [], []
    for s in range(3):
        ans = [
            (bool(rng.random() < 0.5), "OPEN" if k % 2 else "PRESENT")
            for k in range(40)
        ]
        sessions.append(session(tmp_path, f"s{s}", ans, rng))
        truth += [a for a, _ in ans]
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    node = m.SceneNode(
        id="p",
        kind=m.SceneKind.ROOM,
        floor=5,
        xyz=[0.0, 0.0, 0.0],
        nav_node="n",
        label="CR 1",
        updated_at=datetime(2026, 10, 25, tzinfo=UTC),
    )
    scene = m.SceneGraph(
        schema_version="1.0.0", building_id="b", map_version="b_v1-aaaa", nodes=[node]
    )
    (bundle / "scene_graph.json").write_text(scene.model_dump_json())
    models = tmp_path / "models"
    doc = run(bundle, sessions, tmp_path / "out", models, Scorer(np.array(truth), rng))
    assert doc["frames"] == 120
    held = doc["held_out"]["all"]
    assert (
        held["auroc"] > 0.8 and held["sensitivity"] > 0.7 and held["specificity"] > 0.7
    )
    fit = VerifierFit.load(models / "current.json")
    assert set(fit.platt) == {"OPEN", "PRESENT"} and fit.calibration.tau == 0.5
