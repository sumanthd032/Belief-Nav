"""Joining ARCore frames into one model (S7.4b; docs/08 §4.3, §4.4).

Every session, and every segment of a session after a tracking loss, has
its own ARCore frame (``Keyframe.frame``). All of them are metric and
gravity-aligned (+y up), so two frames differ only by a turn about the
vertical and a shift: four degrees of freedom.

1. Each frame is triangulated alone from its own ARCore poses.
2. The verified matches between images of two frames give 3D-3D pairs: a
   keypoint seen in both, with a 3D point in each frame's model.
3. A RANSAC fit of the 4-DoF transform per linked pair of frames; links
   with too few inliers are dropped.
4. A maximum spanning tree over the inlier counts, rooted at the largest
   frame, gives every reachable frame its transform into the root frame.
   Frames that no link reaches are left out and reported.

Floors are linked only through the stair bridges, because the pair gate
never matches two floors directly (``pairs.floor_ok``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from beliefnav_core.config import ReconstructionConfig
from beliefnav_map.keyframes import Keyframe


def yaw_transform(theta: float, t: np.ndarray) -> np.ndarray:
    c, s = math.cos(theta), math.sin(theta)
    m = np.eye(4)
    m[:3, :3] = [[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]]
    m[:3, 3] = t
    return m


def fit_yaw(src: np.ndarray, tgt: np.ndarray) -> np.ndarray:
    """4x4 ``tgt <- src``: a turn about +y and a shift, least squares."""
    ms, mt = src.mean(0), tgt.mean(0)
    a, b = src - ms, tgt - mt
    # R_y maps (x, z) to (c x + s z, -s x + c z).
    num = (a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2]).sum()
    den = (a[:, 0] * b[:, 0] + a[:, 2] * b[:, 2]).sum()
    theta = math.atan2(num, den)
    m = yaw_transform(theta, np.zeros(3))
    m[:3, 3] = mt - m[:3, :3] @ ms
    return m


@dataclass
class Link:
    a: str
    b: str
    T_a_from_b: np.ndarray
    pairs: int
    inliers: int
    rmse_m: float
    # A fallback: a segment joined in its session's frame. Never dropped.
    fixed: bool = False


def yaw_deg(m: np.ndarray) -> float:
    return math.degrees(math.atan2(m[0, 2], m[0, 0]))


def fit_link(
    a: str, b: str, xa: np.ndarray, xb: np.ndarray, cfg: ReconstructionConfig
) -> Link | None:
    """Robust 4-DoF fit ``a <- b`` from 3D-3D pairs."""
    n = len(xa)
    if n < max(2, cfg.join_min_inliers):
        return None
    rng = np.random.default_rng(cfg.align_seed)
    best = np.zeros(n, dtype=bool)
    for _ in range(cfg.join_ransac_iterations):
        pick = rng.choice(n, 2, replace=False)
        if np.linalg.norm((xb[pick[0]] - xb[pick[1]])[[0, 2]]) < 0.1:
            continue
        m = fit_yaw(xb[pick], xa[pick])
        res = np.linalg.norm(xb @ m[:3, :3].T + m[:3, 3] - xa, axis=1)
        inl = res < cfg.join_max_error_m
        if inl.sum() > best.sum():
            best = inl
    if best.sum() < cfg.join_min_inliers:
        return None
    m = fit_yaw(xb[best], xa[best])
    res = np.linalg.norm(xb @ m[:3, :3].T + m[:3, 3] - xa, axis=1)
    inl = res < cfg.join_max_error_m
    m = fit_yaw(xb[inl], xa[inl])
    if inl.sum() < cfg.join_min_inliers:
        return None
    res = np.linalg.norm(xb[inl] @ m[:3, :3].T + m[:3, 3] - xa[inl], axis=1)
    return Link(a, b, m, n, int(inl.sum()), float(np.sqrt((res**2).mean())))


def spanning_tree(
    frames: list[str], links: list[Link], root: str
) -> tuple[dict[str, np.ndarray], list[Link]]:
    """Transforms ``root <- frame`` along a maximum spanning tree (Prim, by
    inlier count). Unreached frames are missing from the result."""
    t = {root: np.eye(4)}
    used: list[Link] = []
    while True:
        best = None
        for lk in links:
            ina, inb = lk.a in t, lk.b in t
            if ina != inb and (
                best is None or (lk.fixed, lk.inliers) > (best.fixed, best.inliers)
            ):
                best = lk
        if best is None:
            break
        if best.a in t:
            t[best.b] = t[best.a] @ best.T_a_from_b
        else:
            t[best.a] = t[best.b] @ np.linalg.inv(best.T_a_from_b)
        used.append(best)
    return {f: t[f] for f in frames if f in t}, used


@dataclass
class WifiSample:
    floor: int | None
    pos: np.ndarray  # camera centre in the frame's own ARCore coordinates
    rssi: dict[str, float]


def wifi_samples(
    kfs: list[Keyframe],
    scans: dict[str, list[tuple[int, dict[str, float]]]],
    max_dt_s: float,
) -> dict[str, list[WifiSample]]:
    """Per frame, its scans placed at the keyframe nearest in time."""
    by_session: dict[str, list[Keyframe]] = {}
    for k in kfs:
        if k.T_A_Cgl is not None:
            by_session.setdefault(k.session, []).append(k)
    out: dict[str, list[WifiSample]] = {}
    for sess, rows in scans.items():
        own = by_session.get(sess)
        if not own:
            continue
        t = np.array([k.t_ns for k in own])
        for t_ns, rssi in rows:
            i = int(np.argmin(np.abs(t - t_ns)))
            if abs(t[i] - t_ns) / 1e9 > max_dt_s or not rssi:
                continue
            k = own[i]
            pos = np.asarray(k.T_A_Cgl).reshape(4, 4)[:3, 3]
            out.setdefault(k.frame, []).append(WifiSample(k.floor, pos, rssi))
    return out


def rssi_distance(a: dict[str, float], b: dict[str, float], missing: float) -> float:
    keys = set(a) | set(b)
    return float(
        np.sqrt(np.mean([(a.get(k, missing) - b.get(k, missing)) ** 2 for k in keys]))
    )


def wifi_error(
    lk: Link,
    samples: dict[str, list[WifiSample]],
    cfg: ReconstructionConfig,
    session_of: dict[str, str] | None = None,
) -> tuple[float | None, int]:
    """Median horizontal distance between where the link puts the smaller
    side's scans and where the larger side heard similar Wi-Fi; None
    without enough scans on a shared floor. The larger side's reference is
    its whole session (segments of a session differ by a few metres at
    most), so a scan is not misplaced because its place lies in another
    segment."""
    session_of = session_of or {}

    def whole(f: str) -> list[WifiSample]:
        sess = session_of.get(f)
        if sess is None:
            return samples.get(f, [])
        return [w for g, ws in samples.items() if session_of.get(g) == sess for w in ws]

    sa, sb = samples.get(lk.a, []), samples.get(lk.b, [])
    if len(whole(lk.a)) >= len(whole(lk.b)):
        ref, moved, t = whole(lk.a), sb, lk.T_a_from_b
    else:
        ref, moved, t = whole(lk.b), sa, np.linalg.inv(lk.T_a_from_b)
    errs = []
    for w in moved:
        cands = [r for r in ref if r.floor is not None and r.floor == w.floor]
        if len(cands) < cfg.join_wifi_k:
            continue
        d = [rssi_distance(w.rssi, r.rssi, cfg.wifi_missing_rssi_dbm) for r in cands]
        near = np.argsort(d)[: cfg.join_wifi_k]
        est = np.mean([cands[i].pos for i in near], axis=0)
        p = t[:3, :3] @ w.pos + t[:3, 3]
        errs.append(float(np.linalg.norm((p - est)[[0, 2]])))
    if len(errs) < cfg.join_wifi_min_samples:
        return None, len(errs)
    return float(np.median(errs)), len(errs)


def correspondences(db_path: Path, models: dict, frame_of: dict[int, str]):
    """3D-3D pairs per (frame a, frame b) from the verified matches between
    their images; ``models`` maps a frame to its triangulated model."""
    import pycolmap

    out: dict[tuple[str, str], tuple[list, list]] = {}
    seen: dict[tuple[str, str], set] = {}
    with pycolmap.Database.open(db_path) as db:
        pair_ids, geoms = db.read_two_view_geometries()
    for pid, g in zip(pair_ids, geoms, strict=True):
        i, j = pycolmap.pair_id_to_image_pair(pid)
        fa, fb = frame_of.get(i), frame_of.get(j)
        if fa is None or fb is None or fa == fb:
            continue
        if fa > fb:
            fa, fb, i, j, swap = fb, fa, j, i, True
        else:
            swap = False
        ra, rb = models[fa], models[fb]
        if i not in ra.images or j not in rb.images:
            continue
        pa, pb = ra.image(i).points2D, rb.image(j).points2D
        xa, xb = out.setdefault((fa, fb), ([], []))
        done = seen.setdefault((fa, fb), set())
        for m in np.asarray(g.inlier_matches):
            ka, kb = (m[1], m[0]) if swap else (m[0], m[1])
            qa, qb = pa[ka], pb[kb]
            if not (qa.has_point3D() and qb.has_point3D()):
                continue
            key = (qa.point3D_id, qb.point3D_id)
            if key in done:
                continue
            done.add(key)
            xa.append(ra.point3D(qa.point3D_id).xyz)
            xb.append(rb.point3D(qb.point3D_id).xyz)
    return {k: (np.asarray(a), np.asarray(b)) for k, (a, b) in out.items() if a}


def join(
    kfs: list[Keyframe],
    names: list[str],
    db_path: Path,
    root: Path,
    out: Path,
    cfg: ReconstructionConfig,
    wifi: dict[str, list[tuple[int, dict[str, float]]]] | None = None,
    bridges: frozenset[str] = frozenset(),
) -> dict:
    """Per frame: ``T_root_from_frame``; also the links used and dropped."""
    from beliefnav_map import reconstruct

    by_frame: dict[str, list[int]] = {}
    for i, k in enumerate(kfs):
        by_frame.setdefault(k.frame, []).append(i)
    frames = sorted(by_frame, key=lambda f: -len(by_frame[f]))
    models = {}
    for n, f in enumerate(frames):
        idx = by_frame[f]
        ref = reconstruct.arcore_reference(
            db_path, [kfs[i] for i in idx], [names[i] for i in idx]
        )
        models[f] = reconstruct.triangulate(ref, db_path, root, out / "frames" / str(n))
    frame_of: dict[int, str] = {}
    name_frame = {names[i]: kfs[i].frame for i in range(len(kfs))}
    for rec in models.values():
        for iid in rec.images:
            frame_of[iid] = name_frame[rec.image(iid).name]
    pairs = correspondences(db_path, models, frame_of)
    session_of = {k.frame: k.session for k in kfs}
    samples = wifi_samples(kfs, wifi or {}, cfg.join_wifi_max_dt_s)
    links, dropped, wifi_checks = [], [], []
    for (a, b), (xa, xb) in sorted(pairs.items()):
        sa, sb = session_of[a], session_of[b]
        if sa != sb and sa in bridges and sb in bridges:
            dropped.append({"a": a, "b": b, "pairs": len(xa), "reason": "bridges"})
            continue
        lk = fit_link(a, b, xa, xb, cfg)
        if lk is None:
            dropped.append({"a": a, "b": b, "pairs": len(xa), "reason": "fit"})
            continue
        # Wi-Fi checks links between sessions; segments of one session share
        # the session's possibly faulty frame, so there cycles decide.
        err, n = (None, 0) if sa == sb else wifi_error(lk, samples, cfg, session_of)
        wifi_checks.append({"a": a, "b": b, "error_m": err, "samples": n})
        if err is not None and err > cfg.join_wifi_max_m:
            dropped.append(
                {"a": a, "b": b, "pairs": len(xa), "reason": "wifi", "error_m": err}
            )
            continue
        links.append(lk)
    layout_report: list[dict] = []
    if cfg.join_layout_shared:
        placed, rejected, layout_report = layout_links(
            kfs, frames, links, samples, bridges, frames[0], cfg
        )
        links = [lk for lk in links if not any(lk is r for r in rejected)] + placed
    # ARCore may come back from a loss in a turned frame (floor 6 S1 turned by
    # 20 to 45 degrees, E-07-05), so segments are joined by fitted links like
    # sessions. A segment that no fitted link reaches falls back to its
    # session's frame, the weakest choice.
    transforms, used, pruned = prune_cycles(frames, links, frames[0], cfg)
    assumed = []
    for f in frames:
        if f in transforms:
            continue
        for g in frames:
            if g in transforms and session_of[g] == session_of[f]:
                links.append(Link(g, f, np.eye(4), 0, 0, float("nan"), fixed=True))
                assumed.append(f)
                break
    if assumed:
        transforms, used, pruned = prune_cycles(frames, links, frames[0], cfg)
    kept = [lk for lk in links if not any(lk is p for p in pruned)]
    return {
        "root": frames[0],
        "transforms": transforms,
        "frames": {
            f: {
                "keyframes": len(by_frame[f]),
                "points": models[f].num_points3D(),
                "joined": f in transforms,
            }
            for f in frames
        },
        "links": [
            {
                "a": lk.a,
                "b": lk.b,
                "pairs": lk.pairs,
                "inliers": lk.inliers,
                "rmse_m": lk.rmse_m,
                "yaw_deg": yaw_deg(lk.T_a_from_b),
                "dy_m": float(lk.T_a_from_b[1, 3]),
                "in_tree": any(lk is u for u in used),
            }
            for lk in links
        ],
        "links_dropped": dropped,
        "wifi_checks": wifi_checks,
        "links_pruned": [
            {
                "a": lk.a,
                "b": lk.b,
                "inliers": lk.inliers,
                "yaw_deg": yaw_deg(lk.T_a_from_b),
            }
            for lk in pruned
        ],
        "same_session_assumed": assumed,
        "layout": layout_report,
        "cycles": cycle_residuals(transforms, kept, used),
        "left_out": [f for f in frames if f not in transforms],
    }


def _residual(transforms: dict, lk: Link) -> tuple[float, float]:
    d = np.linalg.inv(transforms[lk.a] @ lk.T_a_from_b) @ transforms[lk.b]
    return yaw_deg(d), float(np.linalg.norm(d[:3, 3]))


def _tree_path(used: list[Link], a: str, b: str) -> list[Link]:
    """The tree links between ``a`` and ``b``."""
    adj: dict[str, list[tuple[str, Link]]] = {}
    for lk in used:
        adj.setdefault(lk.a, []).append((lk.b, lk))
        adj.setdefault(lk.b, []).append((lk.a, lk))
    prev: dict[str, tuple[str, Link] | None] = {a: None}
    queue = [a]
    while queue:
        n = queue.pop(0)
        for m, lk in adj.get(n, ()):
            if m not in prev:
                prev[m] = (n, lk)
                queue.append(m)
    path, n = [], b
    while prev.get(n) is not None:
        n, lk = prev[n]
        path.append(lk)
    return path


def _greedy(frames: list[str], links: list[Link], cfg: ReconstructionConfig):
    """Groups of frames joined strongest link first: per frame its group
    and its transform from the group's root, the joining and the rejected
    links."""
    group = {f: f for f in frames}
    t_in = {f: np.eye(4) for f in frames}  # group root <- frame
    members = {f: [f] for f in frames}
    used: list[Link] = []
    pruned: list[Link] = []
    for lk in sorted(links, key=lambda lk: (lk.fixed, lk.inliers), reverse=True):
        if lk.a not in group or lk.b not in group:
            continue
        ga, gb = group[lk.a], group[lk.b]
        if ga == gb:
            yaw, shift = _residual(t_in, lk)
            if abs(yaw) > cfg.join_max_cycle_yaw_deg or (
                shift > cfg.join_max_cycle_shift_m
            ):
                pruned.append(lk)
            continue
        # ga <- gb = (ga <- a)(a <- b)(b <- gb)
        g = t_in[lk.a] @ lk.T_a_from_b @ np.linalg.inv(t_in[lk.b])
        for f in members[gb]:
            t_in[f] = g @ t_in[f]
            group[f] = ga
        members[ga] += members.pop(gb)
        used.append(lk)
    return group, t_in, used, pruned


def prune_cycles(
    frames: list[str], links: list[Link], root: str, cfg: ReconstructionConfig
) -> tuple[dict[str, np.ndarray], list[Link], list[Link]]:
    """Join frames strongest link first (fallback links before all). A link
    between two joined groups joins them; a link inside one group is kept
    only if it agrees with the group within the cycle tolerance, otherwise
    it is rejected as the weaker evidence. A weak look-alike link (the floor
    is nearly symmetric under a half turn) cannot then undo a strong one,
    as voting over cycles did (E-07-05). Returns the transforms into
    ``root``, the joining links and the rejected ones."""
    group, t_in, used, pruned = _greedy(frames, links, cfg)
    g0 = group[root]
    to_root = np.linalg.inv(t_in[root])
    transforms = {f: to_root @ t_in[f] for f in frames if group[f] == g0}
    return transforms, used, pruned


def floor_climbs(kfs: list[Keyframe], bridges: frozenset[str]) -> dict[int, float]:
    """Per floor, the camera height above the next floor down, from the stair
    bridges' own ARCore tracks (a minute long, so little drift): the median
    over bridges of the height of their upper-floor keyframes above the
    flat part of their lower floor. Keyframes keep the lower floor's label
    up the stairs until the Stairs end tap, so only those within 0.5 m of
    the bridge's lowest are the floor (E-07-05: 3.56 to 3.66 m, against 2.1
    to 2.6 m with the climb counted)."""
    per: dict[str, dict[int, list[float]]] = {}
    for k in kfs:
        if k.session in bridges and k.floor is not None and k.T_A_Cgl is not None:
            y = float(np.asarray(k.T_A_Cgl).reshape(4, 4)[1, 3])
            per.setdefault(k.session, {}).setdefault(k.floor, []).append(y)
    climbs: dict[int, list[float]] = {}
    for floors in per.values():
        for f in floors:
            if f - 1 in floors:
                low = np.asarray(floors[f - 1])
                flat = low[low <= np.percentile(low, 5) + 0.5]
                climbs.setdefault(f, []).append(
                    float(np.median(floors[f]) - np.median(flat))
                )
    return {f: float(np.median(v)) for f, v in climbs.items()}


def layout_links(
    kfs: list[Keyframe],
    frames: list[str],
    links: list[Link],
    samples: dict[str, list[WifiSample]],
    bridges: frozenset[str],
    root: str,
    cfg: ReconstructionConfig,
) -> tuple[list[Link], list[Link], list[dict]]:
    """Fixed links placing each upper-floor group over the root's floor
    (D-0124), the bridge links whose bridge then starts away from its Wi-Fi
    place (to be dropped), and a report per group."""
    from beliefnav_map import layout
    from beliefnav_map.qa import sample_path

    session_of = {k.frame: k.session for k in kfs}
    floor_votes: dict[str, list[int]] = {}
    for k in kfs:
        if k.floor is not None and k.session not in bridges:
            floor_votes.setdefault(k.frame, []).append(k.floor)
    floor_of = {f: max(set(v), key=v.count) for f, v in floor_votes.items() if v}
    ref_floor = floor_of.get(root)
    if ref_floor is None:
        return [], [], []

    def centres(f: str) -> np.ndarray:
        rows = sorted(
            (k for k in kfs if k.frame == f and k.floor == floor_of.get(f)),
            key=lambda k: k.t_ns,
        )
        c = np.array([np.asarray(k.T_A_Cgl).reshape(4, 4)[:3, 3] for k in rows])
        return c

    ref_c = centres(root)
    ref_path = sample_path(ref_c[:, [0, 2]], cfg.layout_sample_m)
    ref_h = float(np.median(ref_c[:, 1]))
    ref_wifi = [w for w in samples.get(root, []) if w.floor == ref_floor]
    floor_frames = [f for f in frames if f in floor_of and session_of[f] not in bridges]
    within = [
        lk
        for lk in links
        if lk.a in floor_frames
        and lk.b in floor_frames
        and floor_of[lk.a] == floor_of[lk.b]
    ]
    group, t_in, _, _ = _greedy(floor_frames, within, cfg)
    sizes: dict[str, int] = {}
    for k in kfs:
        sizes[k.frame] = sizes.get(k.frame, 0) + 1
    out, reject, report = [], [], []
    for g in sorted({group[f] for f in floor_frames if floor_of[f] != ref_floor}):
        comp = [f for f in floor_frames if group[f] == g]
        best_anchor, best_cands = None, []
        for f in comp:
            if sizes.get(f, 0) < cfg.layout_min_frame_keyframes:
                continue
            path = sample_path(centres(f)[:, [0, 2]], cfg.layout_sample_m)
            cands = layout.candidates(path, ref_path, cfg)
            if cands and (not best_cands or cands[0].share > best_cands[0].share):
                best_anchor, best_cands = f, cands
        if best_anchor is None:
            report.append({"group": comp, "placed": False, "reason": "no overlay"})
            continue
        a = best_anchor
        scored = []
        for cand in best_cands:
            agree, errs, dys, bad = 0, {}, [], []
            for lk in links:
                if lk.fixed:
                    continue
                if lk.a in comp and session_of[lk.b] in bridges:
                    g_f, b, t_gb = lk.a, lk.b, lk.T_a_from_b
                elif lk.b in comp and session_of[lk.a] in bridges:
                    g_f, b, t_gb = lk.b, lk.a, np.linalg.inv(lk.T_a_from_b)
                else:
                    continue
                t_ab = np.linalg.inv(t_in[a]) @ t_in[g_f] @ t_gb  # anchor <- bridge
                e, ys = [], []
                for w in samples.get(b, []):
                    if w.floor != ref_floor or len(ref_wifi) < cfg.join_wifi_k:
                        continue
                    p = t_ab[:3, :3] @ w.pos + t_ab[:3, 3]
                    d = [
                        rssi_distance(w.rssi, r.rssi, cfg.wifi_missing_rssi_dbm)
                        for r in ref_wifi
                    ]
                    near = np.argsort(d)[: cfg.join_wifi_k]
                    est = np.mean([ref_wifi[i].pos[[0, 2]] for i in near], axis=0)
                    e.append(float(np.linalg.norm(cand.apply(p[[0, 2]])[0] - est)))
                    ys.append(ref_h - p[1])
                if len(e) >= cfg.join_wifi_min_samples:
                    med = float(np.median(e))
                    errs[b] = med
                    if med <= cfg.join_wifi_max_m:
                        agree += 1
                        dys += ys
                    else:
                        bad.append(lk)
            scored.append((agree, cand.share, cand, errs, dys, bad))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        agree, _, cand, _, dys, bad = scored[0]
        entry = {
            "group": comp,
            "anchor": a,
            "candidates": [
                {
                    "share": s_[1],
                    "median_m": s_[2].median_m,
                    "bridges_agree": s_[0],
                    "bridge_errors_m": s_[3],
                }
                for s_ in scored
            ],
        }
        if agree == 0:
            entry.update({"placed": False, "reason": "no bridge agrees"})
            report.append(entry)
            continue
        climbs = floor_climbs(kfs, bridges)
        f_up = floor_of[a]
        steps = range(min(ref_floor, f_up) + 1, max(ref_floor, f_up) + 1)
        if all(f in climbs for f in steps):
            # The floor's level from the bridges' climbs: its cameras sit
            # that far above the reference floor's.
            rise = sum(climbs[f] for f in steps) * (1 if f_up > ref_floor else -1)
            dy = ref_h + rise - float(np.median(centres(a)[:, 1]))
        else:
            dy = float(np.median(dys))
        t = layout.to_4x4(cand, dy)
        out.append(Link(root, a, t, 0, 0, float("nan"), fixed=True))
        reject += bad
        entry.update(
            {
                "placed": True,
                "dy_m": dy,
                "bridge_links_rejected": [[lk.a, lk.b] for lk in bad],
            }
        )
        report.append(entry)
    return out, reject, report


def cycle_residuals(
    transforms: dict[str, np.ndarray], links: list[Link], used: list[Link]
) -> list[dict]:
    """For each fitted link outside the tree, how far it disagrees with the
    tree: a large residual marks a wrong link somewhere on the cycle."""
    out = []
    for lk in links:
        if any(lk is u for u in used) or lk.fixed:
            continue
        if lk.a not in transforms or lk.b not in transforms:
            continue
        yaw, shift = _residual(transforms, lk)
        out.append(
            {
                "a": lk.a,
                "b": lk.b,
                "inliers": lk.inliers,
                "yaw_deg": yaw,
                "shift_m": shift,
            }
        )
    return out
