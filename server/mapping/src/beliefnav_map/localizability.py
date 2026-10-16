"""View signatures and localizability v0 (S7.10, P6.1; docs/08 §8).

For every corridor and junction node of the navigation graph and every
heading bin:
- the view: the nearest mapping keyframe within 1.5 m whose heading is
  within 30 degrees of the bin's;
- its signature: the MegaLoc descriptor reduced to 64 dimensions by a PCA
  fitted on the map's keyframes, unit length, times 127 as int8 (the
  convention of the simulated bundles), the text anchors legible from the
  node in that direction and the number of well-observed 3D points in view
  (track length at least 3);
- the aliasing score: the largest cosine similarity to a signature more
  than 10 m away or on another floor.

Localizability ``L(n, b)``: held-out queries judged right or wrong (an
aliasing run, E-06-04) are binned at their true node and heading, and
``L = (successes + k rate) / (trials + k)``, shrunk towards the overall
success rate. Bins without trials get a logistic model on (log view
points, aliasing score, legible texts) once there are enough trials to fit
it, and the overall rate before that. Fitting on one held-out session and
testing on the other checks the calibration of ``L``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.calibration import LogisticCalibrator
from beliefnav_core.calibration.metrics import ece
from beliefnav_core.config import LocalizabilityConfig
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m

PLACE_KINDS = (m.NavNodeKind.CORRIDOR, m.NavNodeKind.JUNCTION)


def heading_of(r_w_ccv: np.ndarray) -> float:
    """Heading of an OpenCV camera (it looks along +z) in the convention of
    ``frames.view_direction``."""
    v = np.asarray(r_w_ccv)[:, 2]
    return math.atan2(-v[0], -v[2])


def angle_diff(a: float, b: float) -> float:
    return abs(fr.wrap_angle(a - b))


@dataclass
class View:
    keyframe: str
    floor: int | None
    xz: np.ndarray
    heading: float
    n_points: int


def pca(desc: np.ndarray, dim: int) -> tuple[np.ndarray, np.ndarray]:
    """Mean and the top ``dim`` principal directions (rows)."""
    x = desc.astype(np.float64)
    mu = x.mean(0)
    _, _, vt = np.linalg.svd(x - mu, full_matrices=False)
    return mu, vt[:dim]


def reduce(desc: np.ndarray, mu: np.ndarray, comp: np.ndarray) -> np.ndarray:
    y = (desc.astype(np.float64) - mu) @ comp.T
    return y / np.maximum(np.linalg.norm(y, axis=-1, keepdims=True), 1e-12)


def to_int8(v: np.ndarray) -> list[int]:
    return [int(x) for x in np.clip(np.round(v * 127.0), -128, 127)]


def legible(
    anchors: list[m.TextAnchor],
    floor: int,
    eye: np.ndarray,
    heading: float,
    cfg: LocalizabilityConfig,
) -> list[str]:
    """Anchors readable from ``eye`` looking along ``heading``: in range,
    in the field of view and facing the camera (as the phone's
    ``visibleAnchors``)."""
    look = fr.view_direction(heading)
    out = []
    for a in anchors:
        if a.floor != floor:
            continue
        to = np.asarray(a.xyz) - eye
        d = float(np.linalg.norm(to))
        if d == 0 or d > a.legibility_m:
            continue
        u = to / d
        if math.degrees(math.acos(np.clip(u @ look, -1, 1))) > cfg.half_fov_deg:
            continue
        facing = math.degrees(math.acos(np.clip(-(u @ np.asarray(a.normal)), -1, 1)))
        if facing <= cfg.max_facing_deg:
            out.append(a.id)
    return out


def features(n_points: np.ndarray, alias: np.ndarray, n_text: np.ndarray) -> np.ndarray:
    return np.c_[np.log1p(n_points), alias, n_text]


@dataclass
class Trial:
    session: str
    floor: int
    xz: np.ndarray
    heading: float
    success: bool


def assign(
    trials: list[Trial],
    nodes: dict[str, m.NavNode],
    bins: int,
    cfg: LocalizabilityConfig,
) -> list[tuple[str, int, bool, str]]:
    """(node, bin, success, session) per trial near a place node."""
    ids = list(nodes)
    pos = np.array([[nodes[i].xyz[0], nodes[i].xyz[2]] for i in ids])
    fl = np.array([nodes[i].floor for i in ids])
    out = []
    for t in trials:
        d = np.linalg.norm(pos - t.xz, axis=1)
        d[fl != t.floor] = np.inf
        k = int(np.argmin(d))
        if d[k] <= cfg.query_node_m:
            out.append((ids[k], fr.heading_bin(t.heading, bins), t.success, t.session))
    return out


def smoothed(rows: list[tuple[str, int, bool, str]]) -> dict[tuple[str, int], tuple]:
    """(node, bin): (successes, trials)."""
    acc: dict[tuple[str, int], list[int]] = {}
    for n, b, ok, _ in rows:
        a = acc.setdefault((n, b), [0, 0])
        a[0] += int(ok)
        a[1] += 1
    return {k: (s, t) for k, (s, t) in acc.items()}


def build(
    nav: m.NavGraph,
    anchors: list[m.TextAnchor],
    views: list[View],
    desc64: dict[str, np.ndarray],
    trials: list[Trial],
    eye_height_m: float,
    bins: int,
    cfg: LocalizabilityConfig,
) -> tuple[m.ViewSignatureSet, dict]:
    places = {n.id: n for n in nav.nodes if n.kind in PLACE_KINDS}
    vxz = np.array([v.xz for v in views])
    vfl = np.array([-1 if v.floor is None else v.floor for v in views])
    rows = []
    for nid, n in places.items():
        xz = np.array([n.xyz[0], n.xyz[2]])
        d = np.linalg.norm(vxz - xz, axis=1)
        near = np.nonzero((d <= cfg.view_max_m) & (vfl == n.floor))[0]
        eye = np.asarray(n.xyz) + np.array([0.0, eye_height_m, 0.0])
        for b in range(bins):
            h = 2.0 * math.pi * b / bins
            ok = [
                i
                for i in near
                if math.degrees(angle_diff(views[i].heading, h)) <= cfg.view_max_deg
            ]
            if not ok:
                continue
            i = min(ok, key=lambda i: d[i])
            v = views[i]
            rows.append(
                {
                    "node": nid,
                    "bin": b,
                    "floor": n.floor,
                    "xz": xz,
                    "keyframe": v.keyframe,
                    "vec": desc64[v.keyframe],
                    "n_points": v.n_points,
                    "text": legible(anchors, n.floor, eye, h, cfg),
                }
            )
    vecs = np.array([r["vec"] for r in rows])
    sims = vecs @ vecs.T
    pos = np.array([r["xz"] for r in rows])
    fl = np.array([r["floor"] for r in rows])
    dist = np.linalg.norm(pos[:, None] - pos[None], axis=2)
    other = (fl[:, None] != fl[None]) | (dist > cfg.alias_distance_m)
    sims[~other] = -1.0
    alias = sims.max(axis=1)
    x = features(
        np.array([r["n_points"] for r in rows]),
        alias,
        np.array([len(r["text"]) for r in rows]),
    )
    key = {(r["node"], r["bin"]): i for i, r in enumerate(rows)}

    assigned = [a for a in assign(trials, places, bins, cfg) if (a[0], a[1]) in key]
    counts = smoothed(assigned)
    report: dict = {
        "signatures": len(rows),
        "trials": len(assigned),
        "bins_with_trials": len(counts),
    }
    rate = float(np.mean([a[2] for a in assigned])) if assigned else 0.5
    cal = fit_fallback(assigned, key, x, cfg)
    if cal is not None:
        report["logistic"] = cal.to_dict()
    if assigned:
        report["held_out"] = held_out(assigned, key, x, cfg)
    report["success_rate"] = rate
    fallback = (
        cal.predict(x)
        if cal is not None and len(assigned) >= cfg.min_trials_logistic
        else np.full(len(rows), rate)
    )
    sigs = []
    loc_rows = []
    for i, r in enumerate(rows):
        c = counts.get((r["node"], r["bin"]))
        k = cfg.prior_strength
        loc = (c[0] + k * rate) / (c[1] + k) if c else float(fallback[i])
        sigs.append(
            m.ViewSignature(
                node=r["node"],
                bin=r["bin"],
                descriptor=to_int8(r["vec"]),
                localizability=round(float(loc), 6),
                alias_score=round(float(np.clip(alias[i], -1, 1)), 6),
                text_ids=r["text"],
                n_points=int(r["n_points"]),
            )
        )
        loc_rows.append(
            {
                "node": r["node"],
                "bin": r["bin"],
                "floor": r["floor"],
                "L": float(loc),
                "source": "empirical" if c else "logistic",
                "successes": c[0] if c else 0,
                "trials": c[1] if c else 0,
                "alias": float(alias[i]),
                "n_points": int(r["n_points"]),
                "text_ids": r["text"],
                "keyframe": r["keyframe"],
            }
        )
    report["empirical_bins"] = sum(r["source"] == "empirical" for r in loc_rows)
    sset = m.ViewSignatureSet(
        schema_version=SCHEMA_VERSION,
        building_id=nav.building_id,
        map_version=nav.map_version,
        heading_bins=bins,
        descriptor_dim=cfg.descriptor_dim,
        signatures=sigs,
    )
    report["rows"] = loc_rows
    return sset, report


def fit_fallback(assigned, key, x, cfg: LocalizabilityConfig):
    """The logistic fallback, fitted on one row per trial; None without both
    outcomes."""
    y = np.array([float(a[2]) for a in assigned])
    if len(set(y)) < 2:
        return None
    rows = x[[key[(a[0], a[1])] for a in assigned]]
    return LogisticCalibrator.fit(rows, y, l2=cfg.logistic_l2)


def held_out(assigned, key, x, cfg: LocalizabilityConfig) -> dict:
    """Fit on one session's trials, predict the other's, both ways: the
    Brier score and ECE of ``L`` per trial, against a constant predictor."""
    sessions = sorted({a[3] for a in assigned})
    if len(sessions) < 2:
        return {}
    ps, ys, base = [], [], []
    for test in sessions:
        train = [a for a in assigned if a[3] != test]
        counts = smoothed(train)
        cal = fit_fallback(train, key, x, cfg)
        if len(train) < cfg.min_trials_logistic:
            cal = None
        rate = float(np.mean([a[2] for a in train])) if train else 0.5
        k = cfg.prior_strength
        for n, b, ok, sess in assigned:
            if sess != test:
                continue
            c = counts.get((n, b))
            if c:
                p = (c[0] + k * rate) / (c[1] + k)
            elif cal is not None:
                p = float(cal.predict(x[[key[(n, b)]]])[0])
            else:
                p = rate
            ps.append(p)
            ys.append(float(ok))
            base.append(rate)
    p, y, b0 = np.array(ps), np.array(ys), np.array(base)
    return {
        "trials": len(y),
        "success_rate": float(y.mean()),
        "brier": float(((p - y) ** 2).mean()),
        "brier_constant": float(((b0 - y) ** 2).mean()),
        "ece": ece(p, y, cfg.reliability_bins),
    }


def figure(nav: m.NavGraph, rows: list[dict]) -> str:
    """HTML with one plan per floor: each place node coloured by its mean
    ``L`` over the heading bins, nodes with held-out trials ringed."""
    import base64
    import io

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    pos = {n.id: (n.xyz[0], n.xyz[2], n.floor) for n in nav.nodes}
    per: dict[str, list[dict]] = {}
    for r in rows:
        per.setdefault(r["node"], []).append(r)
    figs = []
    for f in nav.floors:
        ids = [n for n in per if pos[n][2] == f]
        if not ids:
            continue
        xy = np.array([pos[n][:2] for n in ids])
        val = np.array([np.mean([r["L"] for r in per[n]]) for n in ids])
        tried = np.array([any(r["trials"] for r in per[n]) for n in ids])
        fig, ax = plt.subplots(figsize=(8, 8))
        sc = ax.scatter(xy[:, 0], xy[:, 1], c=val, s=14, cmap="viridis", vmin=0, vmax=1)
        ax.scatter(xy[tried, 0], xy[tried, 1], s=40, facecolors="none", edgecolors="r")
        fig.colorbar(sc, ax=ax, label="mean L over heading bins")
        ax.set_aspect("equal")
        ax.set_title(f"Floor {f}: localizability v0 (red rings: held-out trials)")
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=90)
        plt.close(fig)
        figs.append(base64.b64encode(buf.getvalue()).decode())
    imgs = "".join(f"<img alt='' src='data:image/png;base64,{b}'>" for b in figs)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        "<title>Localizability</title></head><body>"
        f"<h1>Localizability v0</h1>{imgs}</body></html>\n"
    )
