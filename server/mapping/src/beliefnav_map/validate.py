"""Session validator (S7.0, P1.2; docs/08 §3).

Checks a capture session before mapping: the files, monotonic timestamps,
frame drops, tracking-loss spans, image sharpness, floor-label coverage,
depth lag (D-0074), IMU rates and clock samples. Every check gets PASS, WARN
or FAIL with its numbers; the report is written as JSON and as one HTML page
with its charts embedded, so it can be opened on any machine.

    beliefnav-map validate SESSION_DIR [--out DIR]
"""

from __future__ import annotations

import base64
import html
import io
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.config import ValidatorConfig
from beliefnav_core.schemas import capture
from beliefnav_map.session import Session, floor_labels

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
STYLE = (
    "body{font-family:system-ui,sans-serif;max-width:60rem;margin:2rem auto;"
    "padding:0 1rem}table{border-collapse:collapse;width:100%}"
    "td,th{border-bottom:1px solid #ddd;padding:.3rem;text-align:left;"
    "vertical-align:top}img{max-width:100%}"
)


@dataclass
class Check:
    name: str
    status: str
    summary: str
    values: dict[str, Any] = field(default_factory=dict)


@dataclass
class Report:
    session_id: str
    kind: str
    path: str
    duration_s: float
    frames: int
    checks: list[Check]
    loss_spans: list[dict[str, Any]]
    sharpness: list[float]
    intervals_ms: list[float]
    depth_lag_ms: list[float]
    nominal_ms: float = 1e3 / 30

    @property
    def status(self) -> str:
        found = {c.status for c in self.checks}
        return FAIL if FAIL in found else WARN if WARN in found else PASS

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status
        return d


def sharpness(gray: NDArray[np.float64]) -> float:
    """Variance of the 4-neighbour Laplacian: low for blurred images."""
    lap = (
        -4.0 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
    )
    return float(lap.var())


def _gray(img, width: int) -> NDArray[np.float64]:
    from PIL import Image

    im = img.convert("L")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.BILINEAR)
    return np.asarray(im, dtype=np.float64)


def image_sharpness(s: Session, cfg: ValidatorConfig) -> list[float]:
    from PIL import Image

    out = []
    for name in s.image:
        p = s.path / "images" / name if name else None
        if p is not None and p.exists():
            with Image.open(p) as im:
                out.append(sharpness(_gray(im, cfg.blur_width_px)))
    return out


def recording_sharpness(s: Session, cfg: ValidatorConfig) -> list[float]:
    """Sample the MP4 at a fixed rate; OpenCV is needed only for this path."""
    import cv2
    from PIL import Image

    cap = cv2.VideoCapture(str(s.path / "recording.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or float(s.meta.camera.fps_max)
    step = max(1, round(fps / cfg.recording_sample_hz))
    out, k = [], 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if k % step == 0:
            ok, frame = cap.retrieve()
            if ok:
                rgb = Image.fromarray(frame[:, :, ::-1])
                out.append(sharpness(_gray(rgb, cfg.blur_width_px)))
        k += 1
    cap.release()
    return out


def loss_spans(s: Session) -> list[dict[str, Any]]:
    """Untracked stretches after the first tracked frame, as the phone counts them."""
    spans, start, reasons = [], None, set()
    seen = False
    t0 = int(s.t_ns[0]) if len(s.t_ns) else 0
    for t, ok, why in zip(s.t_ns, s.tracking, s.failure, strict=True):
        if ok:
            if start is not None:
                spans.append(
                    {
                        "start_s": (start - t0) / 1e9,
                        "duration_s": (int(t) - start) / 1e9,
                        "reasons": sorted(r for r in reasons if r),
                    }
                )
                start, reasons = None, set()
            seen = True
        elif seen:
            if start is None:
                start = int(t)
            reasons.add(why)
    if start is not None:
        spans.append(
            {
                "start_s": (start - t0) / 1e9,
                "duration_s": (int(s.t_ns[-1]) - start) / 1e9,
                "reasons": sorted(r for r in reasons if r),
                "open_at_end": True,
            }
        )
    return spans


def validate(s: Session, cfg: ValidatorConfig | None = None) -> Report:
    cfg = cfg or ValidatorConfig()
    checks: list[Check] = []
    n = len(s.t_ns)

    # Files.
    missing = [f for f in ("session.json", "frames.jsonl") if f not in s.files]
    if n == 0:
        missing.append("frames (frames.jsonl is empty)")
    if s.meta.path == capture.CapturePath.RECORDING and "recording.mp4" not in s.files:
        missing.append("recording.mp4")
    referenced = [x for x in s.image if x]
    absent = [x for x in referenced if f"images/{x}" not in s.files]
    on_disk = {f.split("/", 1)[1] for f in s.files if f.startswith("images/")}
    unreferenced = sorted(on_disk - set(referenced))
    status = FAIL if missing or absent else (WARN if s.summary is None else PASS)
    checks.append(
        Check(
            "files",
            status,
            "all files present"
            if status == PASS
            else "; ".join(
                filter(
                    None,
                    [
                        f"missing: {', '.join(missing)}" if missing else "",
                        f"{len(absent)} referenced images missing" if absent else "",
                        "no summary.json (the session did not stop cleanly)"
                        if s.summary is None
                        else "",
                    ],
                )
            ),
            {
                "missing": missing,
                "images_referenced": len(referenced),
                "images_missing": len(absent),
                "images_unreferenced": len(unreferenced),
            },
        )
    )
    if n == 0:
        return Report(
            s.meta.session_id, s.meta.kind, str(s.path), 0.0, 0, checks, [], [], [], []
        )

    # Timestamps and drops, by the phone's own rule.
    dt = np.diff(s.t_ns).astype(np.float64) / 1e6
    monotonic = bool(np.all(dt > 0))
    nominal_ms = 1e3 / s.meta.camera.fps_max
    drops = int(np.sum(dt > cfg.drop_factor * nominal_ms))
    share = drops / max(1, len(dt))
    checks.append(
        Check(
            "timestamps",
            PASS if monotonic else FAIL,
            "strictly increasing"
            if monotonic
            else "frame times go backwards or repeat",
            {"monotonic": monotonic},
        )
    )
    values = {
        "dropped": drops,
        "share": share,
        "max_gap_ms": float(dt.max()) if len(dt) else 0.0,
        "median_interval_ms": float(np.median(dt)) if len(dt) else 0.0,
    }
    if s.summary is not None:
        values["phone_dropped"] = s.summary.dropped_frames
    checks.append(
        Check(
            "frame drops",
            WARN if share > cfg.max_drop_share else PASS,
            f"{drops} intervals over {cfg.drop_factor} x {nominal_ms:.1f} ms "
            f"({100 * share:.2f}%), longest gap {values['max_gap_ms']:.0f} ms",
            values,
        )
    )

    # Tracking.
    spans = loss_spans(s)
    first = int(np.argmax(s.tracking)) if s.tracking.any() else n
    after = s.tracking[first:]
    untracked = 1.0 - float(after.mean()) if len(after) else 1.0
    long = [x for x in spans if x["duration_s"] > cfg.long_loss_s]
    status = FAIL if not s.tracking.any() else (
        WARN if untracked > cfg.max_untracked_share or long else PASS
    )  # fmt: skip
    checks.append(
        Check(
            "tracking",
            status,
            f"{100 * (1 - untracked):.1f}% of frames tracked after the first; "
            f"{len(spans)} losses, {len(long)} longer than {cfg.long_loss_s} s",
            {
                "tracked_share": 1 - untracked,
                "losses": len(spans),
                "long_losses": len(long),
                "longest_s": max((x["duration_s"] for x in spans), default=0.0),
                "untracked_before_first_s": (int(s.t_ns[first]) - int(s.t_ns[0])) / 1e9
                if first < n
                else s.duration_s,
            },
        )
    )

    # Sharpness.
    sharp = (
        recording_sharpness(s, cfg)
        if s.meta.path == capture.CapturePath.RECORDING
        else image_sharpness(s, cfg)
    )
    if sharp:
        q = np.percentile(sharp, [5, 20, 50, 95])
        checks.append(
            Check(
                "sharpness",
                PASS,
                f"{len(sharp)} images; Laplacian variance p20 {q[1]:.0f} (the keyframe "
                f"cut, docs/08 §4.1), median {q[2]:.0f}",
                {
                    "images": len(sharp),
                    "p5": q[0],
                    "p20": q[1],
                    "p50": q[2],
                    "p95": q[3],
                },
            )
        )
    else:
        checks.append(Check("sharpness", WARN, "no images to measure", {"images": 0}))

    # Floor labels.
    floors = floor_labels(s)
    labelled = float(np.mean([f is not None for f in floors]))
    kinds = {a.kind for a in s.annotations}
    needs: list[str] = []
    if s.meta.kind == capture.SessionKind.STAIR_BRIDGE:
        needs = [
            k.value
            for k in (
                capture.AnnotationKind.STAIRS_START,
                capture.AnnotationKind.STAIRS_END,
            )
            if k not in kinds
        ]
    if (
        s.meta.kind == capture.SessionKind.LIFT_LOBBY
        and capture.AnnotationKind.LIFT_DOOR not in kinds
    ):
        needs = [capture.AnnotationKind.LIFT_DOOR.value]
    status = WARN if labelled < cfg.min_floor_label_share or needs else PASS
    checks.append(
        Check(
            "floor labels",
            status,
            f"{100 * labelled:.1f}% of frames have a floor label; floors "
            f"{sorted({f for f in floors if f is not None})}"
            + (f"; missing taps: {', '.join(needs)}" if needs else ""),
            {"labelled_share": labelled, "missing_taps": needs},
        )
    )

    # Depth lag.
    lag = [
        (int(t) - d) / 1e6
        for t, d in zip(s.t_ns, s.depth_t_ns, strict=True)
        if d is not None
    ]
    if s.meta.depth:
        late = sum(x > cfg.max_depth_lag_ms for x in lag)
        checks.append(
            Check(
                "depth lag",
                WARN if not lag or late else PASS,
                f"{len(lag)} depth images; lag median "
                f"{np.median(lag) if lag else float('nan'):.0f} ms, "
                f"{late} over {cfg.max_depth_lag_ms:.0f} ms",
                {
                    "depth_images": len(lag),
                    "median_ms": float(np.median(lag)) if lag else None,
                    "max_ms": float(np.max(lag)) if lag else None,
                    "over_limit": late,
                },
            )
        )

    # IMU and clock.
    rates = {
        name: s.imu.rate_hz(k)
        for k, name in (("A", "accel"), ("G", "gyro"), ("M", "mag"))
    }
    slow = [k for k in ("accel", "gyro") if rates[k] < 0.9 * s.meta.imu_rate_hz]
    checks.append(
        Check(
            "imu",
            WARN if slow else PASS,
            ", ".join(f"{k} {v:.0f} Hz" for k, v in rates.items())
            + (f"; below {s.meta.imu_rate_hz} Hz: {', '.join(slow)}" if slow else ""),
            rates,
        )
    )
    expected = 1 + int(s.duration_s // s.meta.clock_period_s)
    checks.append(
        Check(
            "clock",
            WARN if len(s.clock) < expected else PASS,
            f"{len(s.clock)} clock samples (expected at least {expected}); "
            f"{s.wifi_scans} Wi-Fi scans",
            {"samples": len(s.clock), "expected": expected, "wifi_scans": s.wifi_scans},
        )
    )
    return Report(
        s.meta.session_id,
        s.meta.kind,
        str(s.path),
        s.duration_s,
        n,
        checks,
        spans,
        sharp,
        dt.tolist(),
        lag,
        nominal_ms,
    )


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    return base64.b64encode(buf.getvalue()).decode()


def charts(r: Report, cfg: ValidatorConfig) -> list[tuple[str, str]]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = []
    fig, ax = plt.subplots(figsize=(6, 2.6))
    ax.hist(np.clip(r.intervals_ms, 0, 200), bins=60)
    ax.axvline(cfg.drop_factor * r.nominal_ms, color="k", linestyle="--")
    ax.set_xlabel("frame interval, ms (clipped at 200)")
    ax.set_ylabel("frames")
    fig.tight_layout()
    out.append(("Frame intervals; the dashed line is the drop threshold", _png(fig)))
    plt.close(fig)
    if r.sharpness:
        fig, ax = plt.subplots(figsize=(6, 2.6))
        ax.hist(r.sharpness, bins=cfg.blur_bins)
        ax.axvline(float(np.percentile(r.sharpness, 20)), color="k", linestyle="--")
        ax.set_xlabel("sharpness (variance of the Laplacian)")
        ax.set_ylabel("images")
        fig.tight_layout()
        out.append(("Sharpness; the dashed line is the 20th percentile", _png(fig)))
        plt.close(fig)
    if r.depth_lag_ms:
        fig, ax = plt.subplots(figsize=(6, 2.6))
        ax.hist(r.depth_lag_ms, bins=40)
        ax.set_xlabel("depth lag behind its frame, ms")
        ax.set_ylabel("depth images")
        fig.tight_layout()
        out.append(("Depth lag (D-0074)", _png(fig)))
        plt.close(fig)
    return out


def to_html(r: Report, cfg: ValidatorConfig) -> str:
    colour = {PASS: "#1a7f37", WARN: "#9a6700", FAIL: "#cf222e"}
    rows = "".join(
        f"<tr><td>{html.escape(c.name)}</td>"
        f"<td style='color:{colour[c.status]};font-weight:600'>{c.status}</td>"
        f"<td>{html.escape(c.summary)}</td></tr>"
        for c in r.checks
    )
    spans = "".join(
        f"<tr><td>{x['start_s']:.1f}</td><td>{x['duration_s']:.2f}</td>"
        f"<td>{html.escape(', '.join(x['reasons']))}</td></tr>"
        for x in r.loss_spans
    )
    figs = "".join(
        f"<figure><img alt='{html.escape(t)}' src='data:image/png;base64,{b}'>"
        f"<figcaption>{html.escape(t)}</figcaption></figure>"
        for t, b in charts(r, cfg)
    )
    sid = html.escape(r.session_id)
    status = f'<span style="color:{colour[r.status]}">{r.status}</span>'
    no_loss = "<tr><td colspan=3>none</td></tr>"
    return "\n".join(
        [
            '<!doctype html><html lang="en"><head><meta charset="utf-8">',
            f"<title>Session {sid}</title>",
            f"<style>{STYLE}</style></head><body>",
            f"<h1>Session {sid}: {status}</h1>",
            f"<p>{html.escape(r.kind)} session, {r.frames} frames, "
            f"{r.duration_s:.1f} s. {html.escape(r.path)}</p>",
            f"<table><tr><th>check</th><th>status</th><th>result</th></tr>{rows}</table>",
            "<h2>Tracking losses</h2>",
            "<table><tr><th>start, s</th><th>length, s</th><th>reasons</th></tr>"
            f"{spans or no_loss}</table>",
            f"<h2>Charts</h2>{figs}",
            "</body></html>",
            "",
        ]
    )


def write(r: Report, out: Path, cfg: ValidatorConfig) -> tuple[Path, Path]:
    import json

    out.mkdir(parents=True, exist_ok=True)
    j = out / f"validate_{r.session_id}.json"
    h = out / f"validate_{r.session_id}.html"
    j.write_text(
        json.dumps(r.to_dict(), indent=2, default=float) + "\n", encoding="utf-8"
    )
    h.write_text(to_html(r, cfg), encoding="utf-8")
    return j, h
