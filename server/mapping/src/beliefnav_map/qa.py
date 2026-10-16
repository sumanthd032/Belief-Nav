"""Map QA for gate G3 (S7.5; docs/08 §4.6, D-0113).

Checks on a reconstructed model and its keyframes:
- registration rate per session and median reprojection error;
- gravity: the map's +y against ARCore's up, seen from every camera;
- floor height consistency: every keyframe of a floor (bridges excluded)
  near the floor's median camera height;
- cross-floor contamination: no 3D point seen from two floors except
  through stair-bridge keyframes;
- joined frames: links outside the spanning tree agree with it;
- scale between floors of one layout: a 2D similarity (ICP) of each floor's
  walked path onto the first floor's, whose scale must be 1;
- building facts when given: the floor-to-floor height and the floor's
  extent along its corridor axes.

Absolute scale against tape-measured spans stays OPEN until the spans
exist (D-0113). The model is metric with +y up (aligned to ARCore).
"""

from __future__ import annotations

import html
import itertools
import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from beliefnav_core.config import QAConfig
from beliefnav_map.keyframes import Keyframe

PASS, WARN, FAIL, OPEN, SKIP = "PASS", "WARN", "FAIL", "OPEN", "SKIP"


@dataclass
class Check:
    name: str
    status: str
    summary: str
    value: Any = None


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)
    floors: dict[str, Any] = field(default_factory=dict)

    @property
    def status(self) -> str:
        if any(c.status == FAIL for c in self.checks):
            return FAIL
        if any(c.status == WARN for c in self.checks):
            return WARN
        return PASS

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "checks": [asdict(c) for c in self.checks],
            "floors": self.floors,
        }


# Geometry (numpy only).


def sample_path(points: np.ndarray, step_m: float) -> np.ndarray:
    """Points in walking order, thinned to at least ``step_m`` apart."""
    if len(points) == 0:
        return points
    keep = [0]
    for i in range(1, len(points)):
        if np.linalg.norm(points[i] - points[keep[-1]]) >= step_m:
            keep.append(i)
    return points[keep]


def similarity_2d(src: np.ndarray, tgt: np.ndarray) -> tuple[float, float, np.ndarray]:
    """Scale, angle (rad) and shift with ``tgt ~ s R(a) src + t`` (Umeyama)."""
    ms, mt = src.mean(0), tgt.mean(0)
    a, b = src - ms, tgt - mt
    cov = b.T @ a / len(src)
    u, d, vt = np.linalg.svd(cov)
    e = np.eye(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        e[1, 1] = -1.0
    r = u @ e @ vt
    var = (a**2).sum() / len(src)
    s = float(np.trace(np.diag(d) @ e) / var) if var > 0 else 1.0
    return s, math.atan2(r[1, 0], r[0, 0]), mt - s * r @ ms


def nearest(p: np.ndarray, q: np.ndarray, chunk: int = 2048) -> tuple:
    idx = np.empty(len(p), dtype=np.int64)
    dist = np.empty(len(p))
    for i in range(0, len(p), chunk):
        d = np.linalg.norm(p[i : i + chunk, None] - q[None], axis=-1)
        idx[i : i + chunk] = d.argmin(1)
        dist[i : i + chunk] = d.min(1)
    return idx, dist


def icp_scale(src: np.ndarray, tgt: np.ndarray, cfg: QAConfig) -> dict[str, float]:
    """2D similarity of ``src`` onto ``tgt`` by ICP, starting at identity
    (floors joined through the bridges already overlay)."""
    s_tot, a_tot, cur = 1.0, 0.0, src.copy()
    used = np.zeros(len(src), dtype=bool)
    for _ in range(cfg.icp_iterations):
        idx, dist = nearest(cur, tgt)
        used = dist < cfg.icp_max_pair_m
        if used.sum() < 3:
            break
        s, a, t = similarity_2d(cur[used], tgt[idx[used]])
        r = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        cur = s * cur @ r.T + t
        s_tot *= s
        a_tot += a
    _, dist = nearest(cur, tgt)
    used = dist < cfg.icp_max_pair_m
    return {
        "scale": s_tot,
        "angle_deg": math.degrees(a_tot),
        "rms_m": float(np.sqrt((dist[used] ** 2).mean())) if used.any() else math.nan,
        "matched_share": float(used.mean()) if len(used) else 0.0,
    }


def corridor_axes_extent(path: np.ndarray) -> tuple[float, list[float]]:
    """The dominant walking direction (degrees, modulo 90) of a 2D path and
    the 1st to 99th percentile extents along it and across it."""
    steps = np.diff(path, axis=0)
    lens = np.linalg.norm(steps, axis=1)
    ok = lens > 1e-6
    ang = np.arctan2(steps[ok, 1], steps[ok, 0])
    # Directions modulo 90 degrees: average on the circle of 4 times the angle.
    z = (lens[ok] * np.exp(4j * ang)).sum()
    theta = float(np.angle(z) / 4.0)
    r = np.array(
        [[math.cos(-theta), -math.sin(-theta)], [math.sin(-theta), math.cos(-theta)]]
    )
    p = path @ r.T
    lo, hi = np.percentile(p, 1, axis=0), np.percentile(p, 99, axis=0)
    ext = [float(x) for x in hi - lo]
    return math.degrees(theta), ext


# The report.


def _status(ok: bool) -> str:
    return PASS if ok else FAIL


def _num(x: float | None, digits: int = 2) -> str:
    return "n/a" if x is None else f"{x:.{digits}f}"


def evaluate(
    centres: dict[str, np.ndarray],
    kfs: list[Keyframe],
    point_tracks: list[list[str]],
    reconstruction: dict,
    join_report: dict | None,
    bridges: set[str],
    cfg: QAConfig,
) -> Report:
    """``centres``: registered keyframe id to camera centre in the model;
    ``point_tracks``: per 3D point, the ids of the keyframes that see it."""
    rep = Report()
    by_id = {k.id: k for k in kfs}

    total: dict[str, int] = {}
    reg: dict[str, int] = {}
    for k in kfs:
        total[k.session] = total.get(k.session, 0) + 1
        reg[k.session] = reg.get(k.session, 0) + (k.id in centres)
    rates = {s: reg[s] / total[s] for s in total}
    walks = {s: r for s, r in rates.items() if s not in bridges} or rates
    worst = min(walks, key=walks.get)
    rep.checks.append(
        Check(
            "registration",
            _status(walks[worst] >= cfg.min_registration_rate),
            f"{sum(reg[s] for s in walks)} of {sum(total[s] for s in walks)} "
            f"keyframes of the floor walks; lowest {worst} at {walks[worst]:.1%} "
            f"(target {cfg.min_registration_rate:.0%})",
            rates,
        )
    )
    in_bridges = [s for s in rates if s in bridges]
    if in_bridges:
        joined = [s for s in in_bridges if rates[s] > 0]
        rep.checks.append(
            Check(
                "stair bridges joined",
                PASS if len(joined) == len(in_bridges) else WARN,
                f"{len(joined)} of {len(in_bridges)} bridges in the map; missing: "
                + (", ".join(sorted(set(in_bridges) - set(joined))) or "none"),
                {s: rates[s] for s in in_bridges},
            )
        )

    px = reconstruction.get("reprojection_px_median")
    rep.checks.append(
        Check(
            "reprojection",
            _status(px is not None and px < cfg.max_reprojection_px),
            f"median {_num(px)} px (target below {cfg.max_reprojection_px} px); "
            f"mean track length {_num(reconstruction.get('track_length_mean'), 1)}",
            px,
        )
    )

    g = reconstruction.get("gravity_err_deg_median")
    rep.checks.append(
        Check(
            "gravity",
            _status(g is not None and g < cfg.max_gravity_err_deg),
            f"median {_num(g)} deg between the map's +y and ARCore's up "
            f"(target below {cfg.max_gravity_err_deg} deg)",
            g,
        )
    )

    # Floors: bridge keyframes and unlabelled ones are left out.
    floors: dict[int, list[Keyframe]] = {}
    for k in sorted(kfs, key=lambda k: (k.session, k.t_ns)):
        if k.id in centres and k.session not in bridges and k.floor is not None:
            floors.setdefault(k.floor, []).append(k)
    heights = {}
    lines, ok = [], True
    for f, ks in sorted(floors.items()):
        y = np.array([centres[k.id][1] for k in ks])
        med = float(np.median(y))
        share = float((np.abs(y - med) <= cfg.floor_height_tolerance_m).mean())
        heights[f] = med
        ok &= share >= cfg.min_floor_height_share
        lines.append(
            f"floor {f}: {share:.1%} within {cfg.floor_height_tolerance_m} m "
            f"(spread p1 to p99 {np.percentile(y, 99) - np.percentile(y, 1):.2f} m)"
        )
        rep.floors[str(f)] = {
            "keyframes": len(ks),
            "camera_height_median_m": med,
            "height_share_within": share,
        }
    rep.checks.append(
        Check("floor height consistency", _status(ok), "; ".join(lines), heights)
    )

    contaminated = linked = 0
    for track in point_tracks:
        fl = {
            by_id[i].floor
            for i in track
            if by_id[i].session not in bridges and by_id[i].floor is not None
        }
        if len(fl) > 1:
            contaminated += 1
        elif any(by_id[i].session in bridges for i in track):
            linked += 1
    rep.checks.append(
        Check(
            "cross-floor contamination",
            _status(contaminated <= cfg.max_contaminated_points),
            f"{contaminated} points seen from two floors outside the bridges "
            f"(must be {cfg.max_contaminated_points}); {linked} points seen "
            "from a bridge",
            contaminated,
        )
    )

    if join_report is not None:
        cyc = join_report.get("cycles", [])
        bad = [
            c
            for c in cyc
            if abs(c["yaw_deg"]) > cfg.max_cycle_yaw_deg
            or c["shift_m"] > cfg.max_cycle_shift_m
        ]
        left = join_report.get("left_out", [])
        assumed = join_report.get("same_session_assumed", [])
        rep.checks.append(
            Check(
                "joined frames",
                FAIL if bad else (WARN if left else PASS),
                f"{len(join_report.get('links', []))} links, {len(cyc)} outside "
                f"the tree, {len(bad)} disagree beyond {cfg.max_cycle_yaw_deg} deg "
                f"or {cfg.max_cycle_shift_m} m; {len(left)} frames left out; "
                f"{len(assumed)} segments kept in their session's frame",
                {"bad_cycles": bad, "left_out": left, "assumed": assumed},
            )
        )

    keys = sorted(floors)
    if len(keys) >= 2:
        base = sample_path(
            np.array([centres[k.id][[0, 2]] for k in floors[keys[0]]]), cfg.icp_sample_m
        )
        res = {}
        for f in keys[1:]:
            p = sample_path(
                np.array([centres[k.id][[0, 2]] for k in floors[f]]), cfg.icp_sample_m
            )
            res[f] = icp_scale(p, base, cfg)
        worst_f = max(res, key=lambda f: abs(res[f]["scale"] - 1))
        err = abs(res[worst_f]["scale"] - 1)
        rep.checks.append(
            Check(
                "scale between floors",
                _status(err <= cfg.max_floor_scale_error),
                "; ".join(
                    f"floor {f} onto {keys[0]}: scale {r['scale']:.4f}, turn "
                    f"{r['angle_deg']:.2f} deg, rms {r['rms_m']:.2f} m, "
                    f"{r['matched_share']:.0%} matched"
                    for f, r in res.items()
                ),
                res,
            )
        )
        if cfg.floor_height_m is not None:
            diffs = {
                f"{a}-{b}": (heights[b] - heights[a]) / (b - a)
                for a, b in itertools.pairwise(keys)
            }
            worst_d = max(diffs.values(), key=lambda d: abs(d - cfg.floor_height_m))
            height_tol = cfg.max_floor_height_error_m
            rep.checks.append(
                Check(
                    "floor-to-floor height",
                    _status(abs(worst_d - cfg.floor_height_m) <= height_tol),
                    ", ".join(f"{k}: {v:.2f} m" for k, v in diffs.items())
                    + f" (building: {cfg.floor_height_m} m, D-0101)",
                    diffs,
                )
            )

    if cfg.floor_extent_m is not None:
        expect = sorted(cfg.floor_extent_m)
        lines, ok, vals = [], True, {}
        for f in keys:
            path = np.array([centres[k.id][[0, 2]] for k in floors[f]])
            theta, ext = corridor_axes_extent(path)
            got = sorted(ext)
            errs = [abs(g - e) / e for g, e in zip(got, expect, strict=True)]
            ok &= max(errs) <= cfg.max_extent_error
            vals[f] = {"axis_deg": theta, "extent_m": got, "rel_error": errs}
            lines.append(f"floor {f}: {got[0]:.1f} by {got[1]:.1f} m")
        rep.checks.append(
            Check(
                "floor extent",
                _status(ok),
                "; ".join(lines) + f" (building: {expect[0]} by {expect[1]} m, within "
                f"{cfg.max_extent_error:.0%}; consistency only, D-0113)",
                vals,
            )
        )

    rep.checks.append(
        Check(
            "absolute scale (tape)",
            OPEN,
            "no tape-measured spans yet; carried to a college day (D-0113)",
        )
    )
    return rep


# Reading a run and writing the report.


def from_model(model_dir: Path, kfs: list[Keyframe], names: list[str]):
    """Camera centres and point tracks of a COLMAP model, by keyframe id."""
    import pycolmap

    rec = pycolmap.Reconstruction(str(model_dir))
    id_of = {n: k.id for n, k in zip(names, kfs, strict=True)}
    centres, img_id = {}, {}
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        centres[id_of[img.name]] = np.asarray(img.projection_center())
        img_id[iid] = id_of[img.name]
    tracks = [
        sorted({img_id[e.image_id] for e in p.track.elements})
        for p in rec.points3D.values()
    ]
    return centres, tracks


def charts(
    centres: dict[str, np.ndarray], kfs: list[Keyframe], bridges: set[str]
) -> list[tuple[str, str]]:
    import base64
    import io

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def png(fig) -> str:
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=110)
        plt.close(fig)
        return base64.b64encode(buf.getvalue()).decode()

    groups: dict[str, list[np.ndarray]] = {}
    for k in kfs:
        if k.id in centres:
            label = "bridges" if k.session in bridges else f"floor {k.floor}"
            groups.setdefault(label, []).append(centres[k.id])
    out = []
    fig, ax = plt.subplots(figsize=(7, 6))
    for label, pts in sorted(groups.items()):
        p = np.array(pts)
        ax.scatter(p[:, 0], p[:, 2], s=2, label=label)
    ax.set_aspect("equal")
    ax.set_xlabel("x, m")
    ax.set_ylabel("z, m")
    ax.legend(markerscale=5)
    fig.tight_layout()
    out.append(("Plan view of the registered cameras", png(fig)))
    fig, ax = plt.subplots(figsize=(7, 3))
    for label, pts in sorted(groups.items()):
        if label != "bridges":
            ax.hist(np.array(pts)[:, 1], bins=60, alpha=0.7, label=label)
    ax.set_xlabel("camera height y, m")
    ax.set_ylabel("keyframes")
    ax.legend()
    fig.tight_layout()
    out.append(("Camera heights per floor", png(fig)))
    return out


STYLE = (
    "body{font-family:system-ui,sans-serif;max-width:60rem;margin:1rem auto;"
    "padding:0 1rem;color:#1f2328;background:#fff}"
    "table{border-collapse:collapse;width:100%}td,th{border:1px solid #d0d7de;"
    "padding:.3rem .5rem;text-align:left;vertical-align:top}"
    "img{max-width:100%}"
)


def to_html(rep: Report, figures: list[tuple[str, str]], title: str) -> str:
    colour = {
        PASS: "#1a7f37",
        WARN: "#9a6700",
        FAIL: "#cf222e",
        OPEN: "#0969da",
        SKIP: "#57606a",
    }
    rows = "".join(
        f"<tr><td>{html.escape(c.name)}</td>"
        f"<td style='color:{colour[c.status]};font-weight:600'>{c.status}</td>"
        f"<td>{html.escape(c.summary)}</td></tr>"
        for c in rep.checks
    )
    figs = "".join(
        f"<figure><img alt='{html.escape(t)}' src='data:image/png;base64,{b}'>"
        f"<figcaption>{html.escape(t)}</figcaption></figure>"
        for t, b in figures
    )
    t = html.escape(title)
    return "\n".join(
        [
            '<!doctype html><html lang="en"><head><meta charset="utf-8">',
            f"<title>Map QA {t}</title><style>{STYLE}</style></head><body>",
            f"<h1>Map QA {t}: <span style='color:{colour[rep.status]}'>"
            f"{rep.status}</span></h1>",
            "<table><tr><th>check</th><th>status</th><th>result</th></tr>"
            f"{rows}</table>",
            f"<h2>Charts</h2>{figs}",
            "</body></html>",
            "",
        ]
    )


def write(rep: Report, figures, out: Path, title: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "qa.json").write_text(
        json.dumps(rep.to_dict(), indent=2, default=float) + "\n", encoding="utf-8"
    )
    (out / "qa.html").write_text(to_html(rep, figures, title), encoding="utf-8")
