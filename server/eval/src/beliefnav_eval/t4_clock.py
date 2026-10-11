"""Device test T4 (docs/17 section 6): which clock ARCore frame times use on
this phone, and the residual between them and the IMU's clock.

Run from ``server/`` on a capture session in which the phone turns:
    uv run python -m beliefnav_eval.t4_clock --session ~/bn-data/sessions/session_<id>

The clock samples of the session say which clock ARCore frame times sit on
(the boot clock of ``SensorEvent.timestamp`` or ``System.nanoTime()``). The
gyroscope's angular speed and ARCore's rotation speed (from consecutive
poses) are then cross-correlated; the lag that aligns them best is the
residual between the two time bases after that choice. Speeds are compared,
not vectors, so the rotation between camera and IMU is not needed.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from beliefnav_core.config import ClockConfig
from beliefnav_core.config.base import Config
from beliefnav_core.paths import repo_root
from beliefnav_core.schemas import capture
from beliefnav_eval.reporting import Report, record

BOOTTIME = "BOOTTIME"
MONOTONIC = "MONOTONIC"


class T4Config(Config):
    grid_hz: float = 1000.0
    max_lag_ms: float = 300.0
    smooth_ms: float = 20.0
    # Clock samples whose ARCore time lies within this of a clock count as on it.
    clock_match_s: float = 1.0
    # The session must turn at least this fast for long enough to align.
    min_peak_speed_rad_s: float = 0.5


def load_frames(d: Path) -> tuple[np.ndarray, np.ndarray]:
    """Times (ns) and rotations of tracked frames."""
    ts, rs = [], []
    for line in (d / "frames.jsonl").read_text().splitlines():
        f = capture.CaptureFrame.model_validate_json(line)
        if f.tracking == capture.TrackingState.TRACKING:
            ts.append(f.t_ns)
            rs.append(np.asarray(f.T_A_Cgl).reshape(4, 4)[:3, :3])
    return np.asarray(ts, dtype=np.int64), np.asarray(rs)


def load_gyro(d: Path) -> tuple[np.ndarray, np.ndarray]:
    ts, w = [], []
    with (d / "imu.csv").open() as fh:
        for row in csv.DictReader(fh):
            if row["sensor"] == "G":
                ts.append(int(row["t_boot_ns"]))
                w.append([float(row["x"]), float(row["y"]), float(row["z"])])
    return np.asarray(ts, dtype=np.int64), np.asarray(w)


def arcore_speed(ts: np.ndarray, rs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Angular speed between consecutive poses, at the middle of each pair."""
    rel = np.einsum("kji,kjl->kil", rs[:-1], rs[1:])
    cos = np.clip((np.trace(rel, axis1=1, axis2=2) - 1.0) / 2.0, -1.0, 1.0)
    dt = np.diff(ts) / 1e9
    ok = dt > 0
    mid = ts[:-1] + np.diff(ts) // 2
    return mid[ok], np.arccos(cos)[ok] / dt[ok]


def arcore_clock(samples: list[capture.ClockSample], cfg: T4Config) -> str | None:
    with_arcore = [s for s in samples if s.arcore_ns is not None]
    if not with_arcore:
        return None
    boot = np.median([abs(s.arcore_ns - s.boot_ns) for s in with_arcore]) / 1e9
    mono = np.median([abs(s.arcore_ns - s.mono_ns) for s in with_arcore]) / 1e9
    if boot < cfg.clock_match_s:
        return BOOTTIME
    if mono < cfg.clock_match_s:
        return MONOTONIC
    return None


def best_lag(
    ta: np.ndarray, sa: np.ndarray, tg: np.ndarray, sg: np.ndarray, cfg: T4Config
) -> tuple[float, float, list[tuple[float, float]]]:
    """Lag L (ms) with gyro speed at t + L best matching ARCore speed at t."""
    step = 1e9 / cfg.grid_hz
    max_shift = int(cfg.max_lag_ms * 1e6 / step)
    lo = max(ta[0], tg[0]) + max_shift * step
    hi = min(ta[-1], tg[-1]) - max_shift * step
    if hi <= lo:
        raise ValueError("the ARCore and gyro streams barely overlap")
    grid = np.arange(lo - max_shift * step, hi + max_shift * step, step)
    a = np.interp(grid, ta, sa)
    g = np.interp(grid, tg, sg)
    k = max(1, int(cfg.smooth_ms * 1e6 / step))
    kernel = np.ones(k) / k
    a = np.convolve(a, kernel, mode="same")
    g = np.convolve(g, kernel, mode="same")
    core = slice(max_shift, len(grid) - max_shift)
    a0 = a[core] - a[core].mean()
    curve = []
    for s in range(-max_shift, max_shift + 1):
        gs = g[max_shift + s : len(grid) - max_shift + s]
        gs = gs - gs.mean()
        denom = math.sqrt(float((a0 * a0).sum() * (gs * gs).sum()))
        curve.append(float((a0 * gs).sum() / denom) if denom > 0 else 0.0)
    c = np.asarray(curve)
    i = int(np.argmax(c))
    # Parabolic refinement around the peak.
    frac = 0.0
    if 0 < i < len(c) - 1:
        den = c[i - 1] - 2 * c[i] + c[i + 1]
        frac = 0.5 * (c[i - 1] - c[i + 1]) / den if den != 0 else 0.0
    lag_ms = (i - max_shift + frac) * step / 1e6
    pts = [((j - max_shift) * step / 1e6, c[j]) for j in range(0, len(c), 10)]
    return lag_ms, float(c[i]), pts


def run(session: Path, cfg: T4Config, report_dir: Path) -> dict:
    meta = capture.CaptureSession.model_validate_json(
        (session / "session.json").read_text()
    )
    samples = [
        capture.ClockSample.model_validate_json(x)
        for x in (session / "clock.jsonl").read_text().splitlines()
    ]
    clock = arcore_clock(samples, cfg)
    ta, rs = load_frames(session)
    tg, w = load_gyro(session)
    if clock == MONOTONIC:
        # Gyro times onto the monotonic clock with the logged boot minus mono offset.
        off = int(np.median([s.boot_ns - s.mono_ns for s in samples]))
        tg = tg - off
    sa_t, sa = arcore_speed(ta, rs)
    sg = np.linalg.norm(w, axis=1)
    if sa.max() < cfg.min_peak_speed_rad_s:
        raise ValueError("the phone hardly turned: T4 needs rotation")
    lag, corr, curve = best_lag(sa_t, sa, tg, sg, cfg)
    limit = ClockConfig().max_residual_ms
    res = {
        "session": meta.session_id,
        "arcore_clock": clock,
        "frames_tracked": len(ta),
        "gyro_samples": len(tg),
        "peak_speed_rad_s": float(sa.max()),
        "lag_ms": float(lag),
        "correlation": corr,
        "arcore_minus_boot_ms_p50": float(
            np.median([(s.arcore_ns - s.boot_ns) / 1e6 for s in samples if s.arcore_ns])
        ),
        "limit_ms": limit,
        "pass": bool(clock is not None and abs(lag) < limit),
        "curve": curve,
    }
    record(
        "E-04-03",
        {"t4": cfg, "clock": ClockConfig()},
        res,
        {"data": f"capture session {meta.session_id} ({meta.device.model})"},
    )
    rep = Report()
    rep.add(
        "## E-04-03 Test T4: clocks on the Galaxy A56",
        "",
        f"Session `{meta.session_id}`: {len(ta)} tracked frames, {len(tg)} gyro "
        f"samples, peak rotation {sa.max():.2f} rad/s.",
        "",
    )
    rep.table(
        ["measure", "value"],
        [
            ["clock of ARCore frame times", clock or "neither boot nor monotonic"],
            [
                "ARCore frame time minus boot clock at the GL thread, median",
                f"{res['arcore_minus_boot_ms_p50']:.1f} ms",
            ],
            ["residual lag of gyro against ARCore rotation", f"{lag:.2f} ms"],
            ["peak correlation", f"{corr:.3f}"],
            ["pass (residual under limit)", f"{res['pass']} (limit {limit} ms)"],
        ],
    )
    text = "\n".join(rep.lines)
    (report_dir / "step04_t4.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    args = parser.parse_args()
    res = run(args.session.expanduser(), T4Config(), args.report_dir)
    print(json.dumps({k: v for k, v in res.items() if k != "curve"}, indent=1))


if __name__ == "__main__":
    main()
