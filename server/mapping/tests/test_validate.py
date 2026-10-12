import json

import pytest

from beliefnav_core.config import ValidatorConfig
from beliefnav_core.schemas.capture import AnnotationKind, SessionKind
from beliefnav_map import cli, session, synthetic, validate


def run(tmp_path, **kw):
    d = synthetic.write(tmp_path, synthetic.Spec(**kw))
    return validate.validate(session.load(d), ValidatorConfig())


def check(r, name):
    return next(c for c in r.checks if c.name == name)


def test_clean_session_passes(tmp_path):
    r = run(tmp_path)
    assert r.status == validate.PASS, [(c.name, c.summary) for c in r.checks]
    assert check(r, "sharpness").values["images"] == 50


def test_drops_are_counted_like_the_phone(tmp_path):
    r = run(tmp_path, drops_at=[50, 51, 52, 120, 200])
    c = check(r, "frame drops")
    assert c.values["dropped"] == 5 == c.values["phone_dropped"]
    assert c.status == validate.WARN  # 5 of 299 intervals is above 1%
    assert c.values["max_gap_ms"] == pytest.approx(100.0, abs=0.1)


def test_tracking_losses_are_listed_with_reasons(tmp_path):
    r = run(tmp_path, lost=range(100, 190))
    c = check(r, "tracking")
    assert c.values["losses"] == 1 and c.values["long_losses"] == 1
    assert c.status == validate.WARN
    assert r.loss_spans[0]["duration_s"] == pytest.approx(3.0, abs=0.05)
    assert r.loss_spans[0]["reasons"] == ["INSUFFICIENT_FEATURES"]


def test_blurred_images_sit_below_the_sharp_ones(tmp_path):
    blurred = list(range(0, 300, 12))
    d = synthetic.write(tmp_path, synthetic.Spec(blurred=blurred))
    s = session.load(d)
    sharp = validate.image_sharpness(s, ValidatorConfig())
    frames_with_image = [k for k, name in enumerate(s.image) if name]
    flags = [k in blurred for k in frames_with_image]
    assert len(sharp) == len(flags) == 50
    blur_vals = [v for v, b in zip(sharp, flags, strict=True) if b]
    sharp_vals = [v for v, b in zip(sharp, flags, strict=True) if not b]
    assert max(blur_vals) < min(sharp_vals)


def test_unconfirmed_floor_after_stairs_is_flagged(tmp_path):
    r = run(
        tmp_path,
        kind=SessionKind.STAIR_BRIDGE,
        annotations=[
            (10, AnnotationKind.STAIRS_START, None),
            (150, AnnotationKind.STAIRS_END, None),
            (200, AnnotationKind.FLOOR, 6),
        ],
    )
    c = check(r, "floor labels")
    assert c.values["labelled_share"] == pytest.approx(250 / 300)
    assert c.status == validate.WARN
    floors = session.floor_labels(session.load(r.path))
    assert floors[0] == 5 and floors[160] is None and floors[250] == 6


def test_bridge_without_stair_taps_is_flagged(tmp_path):
    r = run(tmp_path, kind=SessionKind.STAIR_BRIDGE)
    assert check(r, "floor labels").values["missing_taps"] == [
        "STAIRS_START",
        "STAIRS_END",
    ]


def test_depth_lag_is_measured(tmp_path):
    r = run(tmp_path, depth_lag_frames=9)
    c = check(r, "depth lag")
    assert c.values["median_ms"] == pytest.approx(300.0, abs=0.1)
    assert c.status == validate.WARN


def test_missing_images_and_summary_fail(tmp_path):
    d = synthetic.write(tmp_path, synthetic.Spec(summary=False))
    next((d / "images").iterdir()).unlink()
    r = validate.validate(session.load(d))
    assert check(r, "files").status == validate.FAIL
    assert r.status == validate.FAIL


def test_cli_writes_json_and_html(tmp_path, capsys):
    d = synthetic.write(tmp_path, synthetic.Spec())
    assert cli.main(["validate", str(d), "--out", str(tmp_path / "out")]) == 0
    j = json.loads(
        (tmp_path / "out" / "validate_20261012T120000Z-SYNTH.json").read_text()
    )
    assert j["status"] == "PASS"
    html = (tmp_path / "out" / "validate_20261012T120000Z-SYNTH.html").read_text()
    assert "data:image/png;base64," in html and "PASS" in html
    assert "PASS" in capsys.readouterr().out


def test_recording_path_samples_the_video(tmp_path):
    cv2 = pytest.importorskip("cv2")
    import numpy as np

    d = synthetic.write(tmp_path, synthetic.Spec(image_every=10**6))
    meta = json.loads((d / "session.json").read_text())
    meta["path"] = "RECORDING"
    (d / "session.json").write_text(json.dumps(meta))
    w = cv2.VideoWriter(
        str(d / "recording.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30, (160, 90)
    )
    rng = np.random.default_rng(0)
    for _ in range(60):
        w.write(rng.integers(0, 256, (90, 160, 3), dtype=np.uint8))
    w.release()
    r = validate.validate(session.load(d))
    assert check(r, "sharpness").values["images"] == 4  # 2 Hz over 2 s of video
