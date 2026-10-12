from itertools import pairwise

import pytest

from beliefnav_core.config import KeyframeConfig
from beliefnav_core.schemas.capture import AnnotationKind
from beliefnav_map import keyframes, session, synthetic


def select(tmp_path, cfg=None, **kw):
    d = synthetic.write(tmp_path, synthetic.Spec(**kw))
    return keyframes.select(session.load(d), cfg or KeyframeConfig())


def test_spacing_follows_distance_walked(tmp_path):
    # 0.8 m/s with an image every 6 frames: 0.16 m apart, so every second one.
    kept, stats = select(tmp_path, frames=600)
    xs = [k.T_A_Cgl[3] for k in kept]
    gaps = [b - a for a, b in pairwise(xs)]
    assert min(gaps) >= 0.30 - 1e-9
    assert stats["path_m"] == pytest.approx(0.8 * 594 / 30, rel=0.01)


def test_blurred_and_untracked_images_are_not_keyframes(tmp_path):
    blurred = list(range(0, 600, 36))
    kept, stats = select(tmp_path, frames=600, blurred=blurred, lost=range(300, 360))
    assert stats["sharpness_cut"] > 0
    times = {k.t_ns for k in kept}
    s = session.load(next(tmp_path.glob("session_*")))
    for k in blurred:
        assert int(s.t_ns[k]) not in times
    for k in range(300, 360):
        assert int(s.t_ns[k]) not in times


def test_turning_on_the_spot_makes_keyframes(tmp_path):
    kept, _ = select(tmp_path, frames=60, speed_m_s=0.0)
    assert len(kept) == 1  # standing still and not turning: only the first
    kept, _ = select(
        tmp_path / "b",
        frames=60,
        speed_m_s=0.0,
        cfg=KeyframeConfig(min_rotation_deg=0.0),
    )
    assert len(kept) > 1


def test_keyframes_carry_floor_labels(tmp_path):
    kept, _ = select(tmp_path, frames=300, annotations=[(150, AnnotationKind.FLOOR, 6)])
    assert {k.floor for k in kept} == {5, 6}


def test_round_trip(tmp_path):
    kept, _ = select(tmp_path)
    keyframes.write(kept, tmp_path / "k.jsonl")
    assert keyframes.read(tmp_path / "k.jsonl") == kept
