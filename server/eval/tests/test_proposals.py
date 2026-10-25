import io
import json

from PIL import Image

from beliefnav_eval.proposals import (
    NEED_CLASSES,
    ProposalTextConfig,
    crop,
    detector_config,
    parse,
)


def test_the_detector_adds_the_need_classes_to_the_step7_vocabulary():
    cfg = detector_config()
    assert (
        cfg.vocabulary[: len(cfg.vocabulary) - len(NEED_CLASSES)][0]
        == "fire extinguisher"
    )
    assert "printer" in cfg.vocabulary and "shoe rack" in cfg.tap_classes


def test_replies_keep_only_known_affordances():
    reply = {
        "shows": True,
        "caption": "A water dispenser.",
        "affordances": ["drinking water", "magic"],
    }
    r = parse("ok " + json.dumps(reply))
    assert r == {
        "shows": True,
        "caption": "A water dispenser.",
        "affordances": ["drinking water"],
    }
    assert parse("no json") == {"shows": False, "caption": "", "affordances": []}


def test_crops_get_a_margin_and_are_turned_upright(tmp_path):
    p = tmp_path / "a.jpg"
    Image.new("RGB", (400, 200)).save(p)
    out = Image.open(
        io.BytesIO(crop(str(p), [100, 50, 140, 70], 1, ProposalTextConfig()))
    )
    # 40 x 20 px grows to the 96 px minimum, then a quarter turn swaps the sides.
    assert out.size == (96, 96)
    out = Image.open(
        io.BytesIO(crop(str(p), [0, 0, 300, 100], 1, ProposalTextConfig()))
    )
    assert out.size == (125, 375)
