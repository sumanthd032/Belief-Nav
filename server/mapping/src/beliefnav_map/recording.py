"""Frames of a recording-path session (the ARCore Recording API, T9; docs/08 §3).

The MP4 holds the 1920x1080 camera video, ARCore's own streams and our custom
track: one ``CaptureFrame`` JSON per camera frame, written with that frame. A
track sample and its video frame carry the same container time (pts), but
the pts do not advance in step with ``t_ns`` (the offset wanders by about
0.2 s within one session), so a video frame is paired with its pose through
the track sample of the same pts, never through a time offset.

PyAV reads both the video and the data track; it is in the ``gpu`` group.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from fractions import Fraction
from pathlib import Path

RECORDING = "recording.mp4"
JPEG_QUALITY = 95


def sample_t_ns(payload: bytes) -> int | None:
    """``t_ns`` of one custom-track sample, or None for any other payload."""
    if not payload.startswith(b"{"):
        return None
    try:
        obj = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(obj, dict) or "T_A_Cgl" not in obj or "t_ns" not in obj:
        return None
    return int(obj["t_ns"])


def pair_track(
    streams: Iterable[tuple[int, Fraction, bytes]],
) -> dict[Fraction, int]:
    """Container time (seconds, exact) to ``t_ns``, from (stream, time,
    payload) packets of the data streams. The custom track is the one stream
    whose samples parse as ``CaptureFrame``; ARCore's own tracks are skipped."""
    per_stream: dict[int, dict[Fraction, int]] = {}
    for index, time, payload in streams:
        t = sample_t_ns(payload)
        if t is not None:
            per_stream.setdefault(index, {})[time] = t
    if not per_stream:
        return {}
    return max(per_stream.values(), key=len)


def _video_stream(container):
    video = [s for s in container.streams.video]
    if not video:
        raise ValueError("no video stream")
    return max(video, key=lambda s: s.codec_context.width)


def read_track(mp4: Path) -> dict[Fraction, int]:
    import av

    with av.open(str(mp4)) as c:
        data = list(c.streams.data)
        packets = (
            (p.stream.index, p.pts * p.stream.time_base, bytes(p))
            for p in c.demux(*data)
            if p.pts is not None
        )
        return pair_track(packets)


def frames(mp4: Path) -> Iterator[tuple[Fraction, object]]:
    """(container time, ``av.VideoFrame``) of the full-size camera video."""
    import av

    with av.open(str(mp4)) as c:
        v = _video_stream(c)
        v.thread_type = "AUTO"
        for f in c.decode(v):
            if f.pts is not None:
                yield f.pts * f.time_base, f
