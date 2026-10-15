"""Keyframes from recording-path sessions (MP4 plus our custom track).

PyAV cannot write a data track, so the MP4 is replaced by a fake that serves
the synthetic session's images as video frames with wandering container
times; the parsing of the track and the pairing by time are the real code.
"""

import json
from fractions import Fraction

import numpy as np
import pytest
from PIL import Image

from beliefnav_core.config import KeyframeConfig
from beliefnav_map import keyframes, recording, session, synthetic


def sample(t_ns):
    return json.dumps({"t_ns": t_ns, "T_A_Cgl": [0.0] * 16}).encode()


def test_only_capture_frames_parse_as_track_samples():
    assert recording.sample_t_ns(sample(42)) == 42
    assert recording.sample_t_ns(b"\x00\x01binary imu") is None
    assert recording.sample_t_ns(b'{"t_ns": 1}') is None
    assert recording.sample_t_ns(b"{not json") is None


def test_the_custom_track_is_the_stream_of_capture_frames():
    t = Fraction(1, 30)
    packets = [
        (4, t, b"\x00imu"),
        (6, t, b'{"other": 1}'),
        (7, t, sample(100)),
        (7, 2 * t, sample(200)),
    ]
    assert recording.pair_track(packets) == {t: 100, 2 * t: 200}
    assert recording.pair_track([]) == {}


class FakeFrame:
    def __init__(self, path):
        self.path = path

    def to_ndarray(self, format):
        assert format == "gray"
        with Image.open(self.path) as im:
            return np.asarray(im.convert("L"))

    def to_image(self):
        with Image.open(self.path) as im:
            return im.convert("RGB")


@pytest.fixture
def recorded(tmp_path, monkeypatch):
    """A synthetic session with an image on every frame, read as a recording.
    Frame 50 has no track sample, and one extra video frame has no pose."""
    d = synthetic.write(
        tmp_path / "s",
        synthetic.Spec(frames=240, image_every=1, lost=range(100, 130)),
    )
    meta = json.loads((d / "session.json").read_text())
    jpeg = session.load(d)
    meta["path"] = "RECORDING"
    (d / "session.json").write_text(json.dumps(meta))
    rng = np.random.default_rng(0)
    # Container times that do not follow t_ns: the offset wanders.
    times = [Fraction(3000 * k + int(rng.integers(0, 900)), 90000) for k in range(240)]
    track = {times[k]: int(jpeg.t_ns[k]) for k in range(240) if k != 50}
    video = [(times[k], FakeFrame(d / "images" / jpeg.image[k])) for k in range(240)]
    video.insert(10, (Fraction(1, 7), FakeFrame(d / "images" / jpeg.image[0])))
    monkeypatch.setattr(recording, "read_track", lambda mp4: track)
    monkeypatch.setattr(recording, "frames", lambda mp4: iter(video))
    return d, jpeg


def test_recording_keyframes_match_the_jpeg_rule(recorded, tmp_path):
    d, jpeg = recorded
    cfg = KeyframeConfig()
    s = session.load(d)
    kept, stats = keyframes.select(s, cfg, tmp_path / "out")
    # The same rule on the same images, without frame 50 (no track sample).
    sharp = keyframes._jpeg_sharpness(jpeg, cfg)
    del sharp[50]
    ks, _ = keyframes.choose(jpeg, sharp, cfg)
    assert [k.t_ns for k in kept] == [int(jpeg.t_ns[k]) for k in ks]
    assert stats["image_frames"] == 240 - 30 - 1  # untracked and unpaired
    assert stats["path"] == "RECORDING"
    for k in kept:
        p = tmp_path / "out" / "images" / s.meta.session_id / f"{k.t_ns}.jpg"
        assert k.image == str(p)
        assert p.exists()
        assert k.T_A_Cgl is not None
        assert k.w == s.image_intrinsics[0].w


def test_recording_needs_a_stage_folder(recorded):
    d, _ = recorded
    with pytest.raises(ValueError, match="needs a folder"):
        keyframes.select(session.load(d), KeyframeConfig())
