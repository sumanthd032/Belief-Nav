"""S6.4, the decisive experiment (docs/10 P1.4; gate G2, docs/16 §5).

How often does a plain localizer put a query on the wrong one of two
look-alike floors? The maps are one reconstruction per floor (mapping runs,
each aligned to its own ARCore frame, so +y is up in both). The queries are
frames of held-out sessions (S2), one about every ``query_spacing_m``, sent at
the routine query size. Per query:

1. MegaLoc top-k over the keyframes of all maps together;
2. LightGlue between the query and each retrieved keyframe;
3. per map, PnP with refinement (hloc's ``pose_from_cluster``) on that map's
   retrieved keyframes;
4. the fix is the map with the most inliers, if it has at least
   ``min_inliers``.

The gravity variant drops, before step 4, any map's fix whose up direction
disagrees with the query's ARCore gravity by more than ``gravity_gate_deg``
(docs/06 §3.2). No floor label, Wi-Fi or ARCore height is used.

Run from ``server/`` with the GPU environment:
    uv run --group gpu python -m beliefnav_map.aliasing \\
        --map 5=RUN_DIR --map 6=RUN_DIR --queries SESSION... --out DIR
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from beliefnav_core.config import (
    AliasingConfig,
    FeatureConfig,
    KeyframeConfig,
    LocalizationConfig,
    MatchConfig,
)


@dataclass
class Fix:
    floor: int
    inliers: int
    gravity_err_deg: float
    # Camera from map as a 3x4 [R|t] (for the drift measurement).
    cam_from_map: list[list[float]] | None = None


@dataclass
class QueryResult:
    query: str
    session: str
    t_ns: int
    floor: int
    # Retrieval: floors of the top-k keyframes, best first.
    retrieved_floors: list[int]
    fixes: list[Fix] = field(default_factory=list)
    T_A_Cgl: list[float] | None = None  # the query's ARCore pose, row-major


def choose(fixes: list[Fix], min_inliers: int, gate_deg: float | None) -> Fix | None:
    """The returned fix: most inliers among the fixes that pass the gates."""
    ok = [
        f
        for f in fixes
        if f.inliers >= min_inliers
        and (gate_deg is None or f.gravity_err_deg <= gate_deg)
    ]
    return max(ok, key=lambda f: f.inliers) if ok else None


def outcomes(
    results: list[QueryResult], min_inliers: int, gate_deg: float | None
) -> list[tuple[bool, bool, int]]:
    """Per query: (localized, wrong floor, inliers of the returned fix)."""
    out = []
    for r in results:
        f = choose(r.fixes, min_inliers, gate_deg)
        out.append(
            (f is not None, f is not None and f.floor != r.floor, f.inliers if f else 0)
        )
    return out


def ratio_ci(
    num: np.ndarray,
    den: np.ndarray,
    block: int,
    samples: int,
    rng: np.random.Generator,
) -> list[float]:
    """95% interval of sum(num) / sum(den) by a block bootstrap over
    consecutive queries, which are not independent."""
    pairs = np.stack([num & den, den], 1).astype(float)
    blocks = np.array(
        [pairs[s : s + block].sum(0) for s in range(0, len(pairs), block)]
    )
    boots = np.empty(samples)
    for i in range(samples):
        n, d = blocks[rng.integers(0, len(blocks), len(blocks))].sum(0)
        boots[i] = n / d if d else np.nan
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    return [float(lo), float(hi)]


def summarize(
    results: list[QueryResult],
    loc: LocalizationConfig,
    cfg: AliasingConfig,
    gate_deg: float | None,
    subset: np.ndarray | None = None,
) -> dict:
    """Rates over the queries (or a subset), with 95% block bootstrap
    intervals. ``wrong_floor_rate`` is over localized queries, as in
    docs/09 §3 ("returned top fixes on the wrong floor")."""
    o = outcomes(results, loc.min_inliers, gate_deg)
    keep = np.ones(len(o), bool) if subset is None else subset
    loc_ = np.array([x[0] for x in o])[keep]
    wrong = np.array([x[1] for x in o])[keep]
    inl = np.array([x[2] for x in o])[keep]
    # The place check needs every query's ARCore pose.
    labels = (
        np.array(place_labels(results, loc, cfg, gate_deg))[keep]
        if all(r.T_A_Cgl is not None for r in results)
        else None
    )
    right_inl = inl[loc_ & ~wrong] if labels is None else inl[labels == "right"]
    tau = (
        float(np.quantile(right_inl, cfg.confident_quantile))
        if len(right_inl)
        else float("inf")
    )
    conf_wrong = wrong & (inl >= tau)
    rng = np.random.default_rng(cfg.seed)

    def rate(num: np.ndarray, den: np.ndarray) -> dict:
        d = int(den.sum())
        if d == 0:
            return {"rate": None, "n": 0, "count": 0, "ci95": None}
        c = int((num & den).sum())
        ci = ratio_ci(num, den, cfg.bootstrap_block, cfg.bootstrap_samples, rng)
        return {"rate": c / d, "n": d, "count": c, "ci95": ci}

    allq = np.ones(len(loc_), bool)
    places = {}
    if labels is not None:
        wrong_place = labels == "wrong_place"
        misleading = wrong | wrong_place
        places = {
            "checked": rate(np.isin(labels, ["right", "wrong_place"]), loc_ & ~wrong),
            "wrong_place": rate(wrong_place, loc_),
            "misleading": rate(misleading, loc_),
            "confidently_misleading": rate(misleading & (inl >= tau), loc_),
            "inliers_wrong_place_p50": float(np.median(inl[wrong_place]))
            if wrong_place.any()
            else None,
        }
    return {
        **places,
        "queries": int(keep.sum()),
        "localized": rate(loc_, allq),
        "wrong_floor": rate(wrong, loc_),
        "wrong_floor_of_all_queries": rate(wrong, allq),
        "confident_inliers": tau,
        "confidently_wrong": rate(conf_wrong, loc_),
        "inliers_right_p50": float(np.median(right_inl)) if len(right_inl) else None,
        "inliers_wrong_p50": float(np.median(inl[wrong])) if wrong.any() else None,
    }


@dataclass
class FloorMap:
    floor: int
    run_dir: Path
    keyframes: list
    names: list[str]
    local_h5: Path
    desc: np.ndarray
    rec: object  # pycolmap.Reconstruction, aligned so +y is up
    image_ids: dict[str, int]

    @classmethod
    def load(cls, floor: int, run_dir: Path) -> FloorMap:
        import pycolmap

        from beliefnav_map import features, keyframes

        st = run_dir / "stages"
        kfs = keyframes.read(st / "keyframes" / "keyframes.jsonl")
        _, names = features.image_names(kfs)
        ids = json.loads((st / "features" / "global_ids.json").read_text())
        if ids != [k.id for k in kfs]:
            raise ValueError(f"{run_dir}: global descriptors out of keyframe order")
        rec = pycolmap.Reconstruction(str(st / "reconstruct" / "model"))
        summary = json.loads((st / "reconstruct" / "reconstruction.json").read_text())
        if not summary[0]["alignment"]["aligned"]:
            raise ValueError(f"{run_dir}: the map is not aligned to gravity")
        desc = np.load(st / "features" / "global.npy").astype(np.float32)
        ids_by_name = {img.name: iid for iid, img in rec.images.items()}
        return cls(
            floor,
            run_dir,
            kfs,
            names,
            st / "features" / "local.h5",
            desc,
            rec,
            ids_by_name,
        )


def make_queries(sessions: list[Path], cfg: AliasingConfig, out: Path) -> list:
    """Query keyframes at the routine query size, with scaled intrinsics."""
    from dataclasses import replace

    from PIL import Image

    from beliefnav_map import keyframes, session

    rule = KeyframeConfig(min_move_m=cfg.query_spacing_m, min_rotation_deg=360.0)
    full = out / "full"
    small = out / "images"
    queries = []
    for d in sessions:
        s = session.load(d)
        kept, _ = keyframes.select(s, rule, full)
        folder = small / s.meta.session_id
        folder.mkdir(parents=True, exist_ok=True)
        for k in kept:
            scale = cfg.query_width_px / k.w
            h = round(k.h * scale)
            path = folder / Path(k.image).name
            with Image.open(k.image) as im:
                im.resize((cfg.query_width_px, h), Image.BOX).save(
                    path, quality=cfg.query_jpeg_quality
                )
            queries.append(
                replace(
                    k,
                    image=str(path),
                    fx=k.fx * scale,
                    fy=k.fy * scale,
                    cx=k.cx * scale,
                    cy=k.cy * scale,
                    w=cfg.query_width_px,
                    h=h,
                )
            )
    return queries


def localize(
    maps: list[FloorMap],
    queries: list,
    loc: LocalizationConfig,
    out: Path,
) -> list[QueryResult]:
    import pycolmap
    from hloc import match_features
    from hloc.localize_sfm import QueryLocalizer, pose_from_cluster

    from beliefnav_core import frames as fr
    from beliefnav_map import features
    from beliefnav_map.reconstruct import gravity_err_deg

    fcfg = FeatureConfig()
    features.extract_local(queries, fcfg, out)
    features.extract_global(queries, fcfg, out)
    q_local = out / "local.h5"
    q_desc = np.load(out / "global.npy").astype(np.float32)
    _, q_names = features.image_names(queries)

    db = np.concatenate([m.desc for m in maps])
    owner = np.concatenate([np.full(len(m.names), i) for i, m in enumerate(maps)])
    offset = np.cumsum([0] + [len(m.names) for m in maps])
    sim = q_desc @ db.T
    k = min(loc.retrieval_top_k, db.shape[0])
    top = np.argsort(-sim, axis=1)[:, :k]

    conf = match_features.confs[MatchConfig().matcher]
    matches = []
    for i, m in enumerate(maps):
        pairs = out / f"pairs_floor{m.floor}.txt"
        pairs.write_text(
            "".join(
                f"{q_names[qi]} {m.names[j - offset[i]]}\n"
                for qi in range(len(queries))
                for j in top[qi]
                if owner[j] == i
            ),
            encoding="utf-8",
        )
        path = out / f"matches_floor{m.floor}.h5"
        match_features.match_from_paths(conf, pairs, path, q_local, m.local_h5)
        matches.append(path)

    results = []
    for qi, q in enumerate(queries):
        r = QueryResult(
            query=q_names[qi],
            session=q.session,
            t_ns=q.t_ns,
            floor=q.floor,
            retrieved_floors=[maps[owner[j]].floor for j in top[qi]],
            T_A_Cgl=q.T_A_Cgl,
        )
        cam = pycolmap.Camera(
            model="PINHOLE", width=q.w, height=q.h, params=[q.fx, q.fy, q.cx, q.cy]
        )
        px = loc.reprojection_px_at_640 * q.w / 640.0
        a = fr.cv_from_gl(np.asarray(q.T_A_Cgl).reshape(4, 4))
        for i, m in enumerate(maps):
            # Keyframes the mapper did not register have no 3D points.
            ids = [
                m.image_ids[m.names[j - offset[i]]]
                for j in top[qi]
                if owner[j] == i and m.names[j - offset[i]] in m.image_ids
            ]
            if not ids:
                continue
            localizer = QueryLocalizer(
                m.rec,
                {
                    "estimation": {
                        "ransac": {
                            "max_error": px,
                            "max_num_trials": loc.ransac_max_iterations,
                        }
                    }
                },
            )
            ret, _ = pose_from_cluster(
                localizer, q_names[qi], cam, ids, q_local, matches[i]
            )
            if ret is None:
                continue
            r.fixes.append(
                Fix(
                    floor=m.floor,
                    inliers=int(ret["num_inliers"]),
                    gravity_err_deg=gravity_err_deg(
                        ret["cam_from_world"].rotation.matrix(), a[:3, :3].T
                    ),
                    cam_from_map=ret["cam_from_world"].matrix().tolist(),
                )
            )
        results.append(r)
    return results


def yaw_about_up(r: np.ndarray) -> np.ndarray:
    """The rotation about +y closest to ``r``."""
    from beliefnav_core import frames as fr

    return fr.rot_y(math.atan2(r[0, 2] - r[2, 0], r[0, 0] + r[2, 2]))


def _fix_positions(rs: list[QueryResult], loc, gate_deg):
    """Per query of one session (in time order): path walked by ARCore, the
    ARCore pose (world from camera, OpenCV), and the chosen fix."""
    from beliefnav_core import frames as fr

    a = [fr.cv_from_gl(np.asarray(r.T_A_Cgl).reshape(4, 4)) for r in rs]
    steps = [0.0] + [
        float(np.linalg.norm(a[k][:3, 3] - a[k - 1][:3, 3])) for k in range(1, len(a))
    ]
    fixes = [choose(r.fixes, loc.min_inliers, gate_deg) for r in rs]
    return np.cumsum(steps), a, fixes


def _map_pose(f: Fix) -> tuple[np.ndarray, np.ndarray]:
    """Centre and world-from-camera rotation of a fix in the map."""
    cw = np.asarray(f.cam_from_map)
    r_m = cw[:3, :3].T
    return -r_m @ cw[:3, 3], r_m


def fit_heading(
    pa: np.ndarray, pm: np.ndarray, tol: float, iters: int, rng: np.random.Generator
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """RANSAC heading (about +y) and offset taking ARCore centres ``pa`` to
    map centres ``pm``; returns the rotation, offset and inlier mask."""
    from beliefnav_core import frames as fr

    best = (np.eye(3), np.zeros(3), np.zeros(len(pa), bool))
    for _ in range(iters):
        i, j = rng.choice(len(pa), 2, replace=False)
        da, dm = pa[j] - pa[i], pm[j] - pm[i]
        if np.hypot(da[0], da[2]) < tol:
            continue
        rot = fr.rot_y(math.atan2(dm[0], dm[2]) - math.atan2(da[0], da[2]))
        off = pm[i] - rot @ pa[i]
        ok = np.linalg.norm(pa @ rot.T + off - pm, axis=1) <= tol
        if ok.sum() > best[2].sum():
            best = (rot, off, ok)
    return best


def place_labels(
    results: list[QueryResult],
    loc: LocalizationConfig,
    cfg: AliasingConfig,
    gate_deg: float | None,
) -> list[str]:
    """Per query: "none" (no fix), "wrong_floor", "right" or "wrong_place"
    (right floor, but not where ARCore and the nearby fixes put it), or
    "unchecked" (too few right-floor fixes nearby to judge)."""
    rng = np.random.default_rng(cfg.seed)
    labels: dict[int, str] = {}
    for sess in sorted({r.session for r in results}):
        idx = sorted(
            (i for i, r in enumerate(results) if r.session == sess),
            key=lambda i: results[i].t_ns,
        )
        rs = [results[i] for i in idx]
        path, a, fixes = _fix_positions(rs, loc, gate_deg)
        same = [
            k for k, f in enumerate(fixes) if f is not None and f.floor == rs[k].floor
        ]
        pm = {k: _map_pose(fixes[k])[0] for k in same}
        for k, (r, f) in enumerate(zip(rs, fixes, strict=True)):
            if f is None:
                labels[idx[k]] = "none"
                continue
            if f.floor != r.floor:
                labels[idx[k]] = "wrong_floor"
                continue
            near = [
                j
                for j in same
                if j != k and abs(path[j] - path[k]) <= cfg.place_window_m
            ]
            if len(near) < cfg.place_min_support:
                labels[idx[k]] = "unchecked"
                continue
            rot, off, ok = fit_heading(
                np.array([a[j][:3, 3] for j in near]),
                np.array([pm[j] for j in near]),
                cfg.place_tolerance_m,
                cfg.place_ransac_iterations,
                rng,
            )
            if ok.sum() < cfg.place_min_support:
                labels[idx[k]] = "unchecked"
                continue
            e = np.linalg.norm(rot @ a[k][:3, 3] + off - pm[k])
            labels[idx[k]] = "right" if e <= cfg.place_tolerance_m else "wrong_place"
    return [labels[i] for i in range(len(results))]


def truth_alignments(
    rs: list[QueryResult], labels: list[str], loc, acfg: AliasingConfig
) -> list[np.ndarray | None]:
    """Per query of one session (time order): T_{M<-A} from the right-place
    fixes within the path window, or None where too few support it."""
    from beliefnav_core import frames as fr

    rng = np.random.default_rng(acfg.seed)
    a = [fr.cv_from_gl(np.asarray(r.T_A_Cgl).reshape(4, 4)) for r in rs]
    steps = [0.0] + [
        float(np.linalg.norm(a[k][:3, 3] - a[k - 1][:3, 3])) for k in range(1, len(a))
    ]
    path = np.cumsum(steps)
    right = [k for k, lab in enumerate(labels) if lab == "right"]
    pm = {k: _map_pose(choose(rs[k].fixes, loc.min_inliers, None))[0] for k in right}
    out: list[np.ndarray | None] = []
    for k in range(len(rs)):
        near = [j for j in right if abs(path[j] - path[k]) <= acfg.place_window_m]
        if len(near) < acfg.place_min_support:
            out.append(None)
            continue
        rot, off, ok = fit_heading(
            np.array([a[j][:3, 3] for j in near]),
            np.array([pm[j] for j in near]),
            acfg.place_tolerance_m,
            acfg.place_ransac_iterations,
            rng,
        )
        out.append(fr.se3(rot, off) if ok.sum() >= acfg.place_min_support else None)
    return out


def drift(
    results: list[QueryResult],
    loc: LocalizationConfig,
    cfg: AliasingConfig,
    gate_deg: float | None,
) -> dict:
    """ARCore drift of the query sessions, measured against their right-floor
    fixes: over each stretch of a set length, ARCore's displacement, turned
    by the heading offset at the stretch's start, against the map's
    displacement. The maps never saw these sessions."""
    from beliefnav_core import frames as fr

    labels = place_labels(results, loc, cfg, gate_deg)
    right = {id(r) for r, lab in zip(results, labels, strict=True) if lab == "right"}
    per_len: dict[float, list[float]] = {x: [] for x in cfg.drift_lengths_m}
    for sess in sorted({r.session for r in results}):
        rs = sorted((r for r in results if r.session == sess), key=lambda r: r.t_ns)
        a = [fr.cv_from_gl(np.asarray(r.T_A_Cgl).reshape(4, 4)) for r in rs]
        steps = [0.0] + [
            float(np.linalg.norm(a[k][:3, 3] - a[k - 1][:3, 3]))
            for k in range(1, len(a))
        ]
        path = np.cumsum(steps)
        good = []
        for k, r in enumerate(rs):
            f = choose(r.fixes, loc.min_inliers, gate_deg)
            if id(r) not in right or f.cam_from_map is None:
                continue
            cw = np.asarray(f.cam_from_map)
            r_m = cw[:3, :3].T
            good.append((path[k], a[k][:3, 3], a[k][:3, :3], -r_m @ cw[:3, 3], r_m))
        for i, (s_i, pa_i, ra_i, pm_i, rm_i) in enumerate(good):
            turn = yaw_about_up(rm_i @ ra_i.T)
            for length in cfg.drift_lengths_m:
                tol = cfg.drift_length_tolerance * length
                far = [g for g in good[i + 1 :] if abs(g[0] - s_i - length) <= tol]
                if not far:
                    continue
                _, pa_j, _, pm_j, _ = min(far, key=lambda g: abs(g[0] - s_i - length))
                e = turn @ (pa_j - pa_i) - (pm_j - pm_i)
                per_len[length].append(float(np.linalg.norm(e)))
    return {
        f"{length:g}m": {
            "n": len(v),
            "median_m": float(np.median(v)) if v else None,
            "p90_m": float(np.percentile(v, 90)) if v else None,
            "median_percent": float(100 * np.median(v) / length) if v else None,
        }
        for length, v in per_len.items()
    }


def report(
    results: list[QueryResult], loc: LocalizationConfig, cfg: AliasingConfig
) -> dict:
    """The G2 table: plain and gravity-checked, over all queries and over
    the aliased ones (the other floor appears in the retrieval top-k, or is
    the top-1)."""
    other_in_top = np.array(
        [any(f != r.floor for f in r.retrieved_floors) for r in results]
    )
    other_top1 = np.array(
        [bool(r.retrieved_floors) and r.retrieved_floors[0] != r.floor for r in results]
    )
    table = {}
    for variant, gate in (("plain", None), ("gravity", loc.gravity_gate_deg)):
        table[variant] = {
            "all": summarize(results, loc, cfg, gate),
            "other_floor_in_top_k": summarize(results, loc, cfg, gate, other_in_top),
            "other_floor_top_1": summarize(results, loc, cfg, gate, other_top1),
        }
    return table


def read_results(path: Path) -> list[QueryResult]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        d["fixes"] = [Fix(**f) for f in d["fixes"]]
        out.append(QueryResult(**d))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--map", action="append", required=True, help="FLOOR=RUN_DIR")
    ap.add_argument("--queries", nargs="+", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--report-only",
        action="store_true",
        help="recompute the metrics from OUT/results.jsonl",
    )
    args = ap.parse_args(argv)
    cfg, loc = AliasingConfig(), LocalizationConfig()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.report_only:
        results = read_results(args.out / "results.jsonl")
        queries = []
    else:
        maps = []
        for spec in args.map:
            floor, run = spec.split("=", 1)
            maps.append(FloorMap.load(int(floor), Path(run).expanduser()))
        queries = make_queries([p.expanduser() for p in args.queries], cfg, args.out)
        results = localize(maps, queries, loc, args.out)
        (args.out / "results.jsonl").write_text(
            "".join(json.dumps(asdict(r)) + "\n" for r in results), encoding="utf-8"
        )
    doc = {
        "configs": {"aliasing": cfg.model_dump(), "localization": loc.model_dump()},
        "maps": dict(spec.split("=", 1) for spec in args.map),
        "query_sessions": [str(p) for p in args.queries],
        "query_floors": sorted({r.floor for r in results}),
        "place_labels": {
            v: dict(Counter(place_labels(results, loc, cfg, g)))
            for v, g in (("plain", None), ("gravity", loc.gravity_gate_deg))
        },
        "table": report(results, loc, cfg),
        "drift": drift(results, loc, cfg, loc.gravity_gate_deg),
    }
    (args.out / "metrics.json").write_text(
        json.dumps(doc, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(doc["table"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
