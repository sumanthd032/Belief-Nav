"""Device test T9 (docs/17 section 6): the ARCore Recording API on this phone.

Run from ``server/`` on a capture session recorded with the RECORDING path:
    uv run python -m beliefnav_eval.t9_recording --session SESSION_FOLDER

Reads the MP4's streams with ffprobe (video resolution, frame rate, codec,
the data tracks), extracts our custom track (one ``CaptureFrame`` JSON per
camera frame) with ffmpeg, and checks it against ``frames.jsonl``: the poses
must be usable without ARCore playback (docs/08 §3).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from beliefnav_core.paths import repo_root
from beliefnav_core.schemas import capture
from beliefnav_eval.reporting import Report, record

RECORDING = "recording.mp4"


def probe(mp4: Path) -> dict:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(out.stdout)


def extract(mp4: Path, index: int) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "track.bin"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(mp4),
                "-map",
                f"0:{index}",
                "-c",
                "copy",
                "-f",
                "data",
                str(out),
            ],
            check=True,
        )
        return out.read_bytes()


def json_objects(blob: bytes) -> list[dict]:
    """Track samples are JSON objects back to back, without separators."""
    text = blob.decode("utf-8", errors="replace")
    dec = json.JSONDecoder()
    objs, i = [], 0
    while True:
        i = text.find("{", i)
        if i < 0:
            return objs
        try:
            obj, end = dec.raw_decode(text, i)
        except json.JSONDecodeError:
            i += 1
            continue
        objs.append(obj)
        i = end


def run(session: Path, report_dir: Path) -> dict:
    meta = capture.CaptureSession.model_validate_json(
        (session / "session.json").read_text()
    )
    mp4 = session / RECORDING
    info = probe(mp4)
    streams = info["streams"]
    video = [s for s in streams if s.get("codec_type") == "video"]
    data = [s for s in streams if s.get("codec_type") == "data"]
    frames = {
        f.t_ns: f
        for f in (
            capture.CaptureFrame.model_validate_json(x)
            for x in (session / "frames.jsonl").read_text().splitlines()
        )
    }
    track, matched, exact = [], 0, 0
    for s in data:
        objs = json_objects(extract(mp4, s["index"]))
        if objs and "T_A_Cgl" in objs[0]:
            track = [capture.CaptureFrame.model_validate(o) for o in objs]
            break
    for f in track:
        ref = frames.get(f.t_ns)
        if ref is not None:
            matched += 1
            exact += int(ref.T_A_Cgl == f.T_A_Cgl)
    v = video[0] if video else {}
    res = {
        "session": meta.session_id,
        "video": {
            "width": v.get("width"),
            "height": v.get("height"),
            "codec": v.get("codec_name"),
            "frame_rate": v.get("avg_frame_rate"),
            "bit_rate": v.get("bit_rate"),
            "frames": v.get("nb_frames"),
        },
        "duration_s": float(info["format"].get("duration", 0.0)),
        "size_mb": mp4.stat().st_size / 2**20,
        "data_tracks": [{"index": s["index"], "tags": s.get("tags", {})} for s in data],
        "track_samples": len(track),
        "frames_logged": len(frames),
        "track_matched": matched,
        "track_pose_exact": exact,
    }
    res["pass"] = bool(video) and len(track) > 0 and exact == len(track)
    record(
        "E-04-04",
        {},
        res,
        {"data": f"capture session {meta.session_id} ({meta.device.model})"},
    )
    rep = Report()
    rep.add("## E-04-04 Test T9: ARCore Recording API on the Galaxy A56", "")
    rep.table(
        ["measure", "value"],
        [
            [
                "video",
                f"{v.get('width')}x{v.get('height')} {v.get('codec_name')}"
                f" at {v.get('avg_frame_rate')}",
            ],
            ["length, size", f"{res['duration_s']:.0f} s, {res['size_mb']:.0f} MB"],
            ["data tracks", str(len(data))],
            ["custom track samples, frames logged", f"{len(track)}, {len(frames)}"],
            ["samples whose pose equals frames.jsonl", f"{exact} of {len(track)}"],
            ["pass", str(res["pass"])],
        ],
    )
    text = "\n".join(rep.lines)
    (report_dir / "step04_t9.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    args = parser.parse_args()
    run(args.session.expanduser(), args.report_dir)


if __name__ == "__main__":
    main()
