"""The stages of ``beliefnav-map`` in the order they run (docs/08)."""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from beliefnav_core.config import (
    FeatureConfig,
    FrameConfig,
    KeyframeConfig,
    LocalizabilityConfig,
    MatchConfig,
    NavGraphConfig,
    PairConfig,
    PoiProposalConfig,
    QAConfig,
    ReconstructionConfig,
    TextAnchorConfig,
    ValidatorConfig,
    VideoKeyframeConfig,
)
from beliefnav_core.schemas import capture
from beliefnav_map import (
    anchors,
    features,
    frame,
    keyframes,
    localizability,
    matching,
    navgraph,
    pairs,
    pois,
    qa,
    reconstruct,
    session,
    validate,
    video,
)
from beliefnav_map.pipeline import Context, Pipeline, Stage


def run_validate(ctx: Context, cfg: ValidatorConfig, out: Path) -> dict[str, Any]:
    """Validate every session; a failed session stops the run."""
    rows = []
    for d in ctx.sessions:
        r = validate.validate(session.load(d), cfg)
        validate.write(r, out, cfg)
        rows.append({"session": r.session_id, "status": r.status})
    failed = [x["session"] for x in rows if x["status"] == validate.FAIL]
    if failed:
        raise RuntimeError(f"sessions failed validation: {', '.join(failed)}")
    counts = {
        s: sum(x["status"] == s for x in rows) for s in (validate.PASS, validate.WARN)
    }
    return {
        "sessions": rows,
        "summary": f"{counts['PASS']} pass, {counts['WARN']} with warnings",
    }


def run_keyframes(ctx: Context, cfg: KeyframeConfig, out: Path) -> dict[str, Any]:
    kept, stats = [], []
    for d in ctx.sessions:
        k, st = keyframes.select(session.load(d), cfg, out)
        kept += k
        stats.append(st)
    keyframes.write(kept, out / "keyframes.jsonl")
    path_m = sum(x["path_m"] for x in stats)
    images = sum(x["image_frames"] for x in stats)
    return {
        "sessions": stats,
        "keyframes": len(kept),
        "summary": f"{len(kept)} keyframes from {images} images over {path_m:.0f} m",
    }


def run_features(ctx: Context, cfg: FeatureConfig, out: Path) -> dict[str, Any]:
    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    local = features.extract_local(kfs, cfg, out)
    glob = features.extract_global(kfs, cfg, out)
    return {
        **local,
        **glob,
        "keyframes": len(kfs),
        "summary": f"{len(kfs)} keyframes, median {local['keypoints_median']:.0f} "
        f"keypoints, MegaLoc {glob['global_dim']}-d",
    }


def run_pairs(ctx: Context, cfg: PairConfig, out: Path) -> dict[str, Any]:
    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    desc = np.load(ctx.stage_dir("features") / "global.npy")
    loaded = [session.load(d) for d in ctx.sessions if d.is_dir()]
    climbing = pairs.climbing_keyframes(kfs, loaded)
    found, stats = pairs.select(kfs, desc, climbing, cfg, frozenset(_bridges(ctx)))
    stats["climbing_keyframes"] = len(climbing)
    _, names = features.image_names(kfs)
    pairs.write(found, names, out)
    per, gated = stats["per_keyframe"], stats["retrieval_rejected"]["floor"]
    if stats["floor_rule_violations"]:
        raise RuntimeError(
            f"{stats['floor_rule_violations']} pairs break the floor rule"
        )
    return {
        **stats,
        "summary": f"{stats['pairs']} pairs ({per:.1f} per keyframe), {gated} "
        "retrieval pairs gated by floor, 0 floor-rule violations",
    }


def _bridges(ctx: Context) -> set[str]:
    return {
        s.meta.session_id
        for s in (session.load(d) for d in ctx.sessions if d.is_dir())
        if s.meta.kind == capture.SessionKind.STAIR_BRIDGE
    }


def run_qa(ctx: Context, cfg: QAConfig, out: Path) -> dict[str, Any]:
    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    _, names = features.image_names(kfs)
    rdir = ctx.stage_dir("reconstruct")
    main = json.loads((rdir / "reconstruction.json").read_text())[0]
    join_path = rdir / "join.json"
    join_report = json.loads(join_path.read_text()) if join_path.exists() else None
    bridges = _bridges(ctx)
    centres, tracks = qa.from_model(rdir / "model", kfs, names)
    done = json.loads((rdir / "done.json").read_text())
    excluded = set(done["result"].get("excluded_frames", []))
    kfs = [k for k in kfs if k.frame not in excluded]
    rep = qa.evaluate(centres, kfs, tracks, main, join_report, bridges, cfg)
    qa.write(rep, qa.charts(centres, kfs, bridges), out, ctx.run_dir.name)
    counts = {
        s: sum(c.status == s for c in rep.checks)
        for s in (qa.PASS, qa.WARN, qa.FAIL, qa.OPEN)
    }
    return {
        "status": rep.status,
        "checks": {c.name: c.status for c in rep.checks},
        "summary": f"G3 {rep.status}: {counts['PASS']} pass, {counts['WARN']} "
        f"warn, {counts['FAIL']} fail, {counts['OPEN']} open",
    }


def run_frame(ctx: Context, cfg: FrameConfig, out: Path) -> dict[str, Any]:
    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    rdir = ctx.stage_dir("reconstruct")
    main = json.loads((rdir / "reconstruction.json").read_text())
    floors = json.loads((ctx.stage_dir("qa") / "qa.json").read_text())["floors"]
    heights = {int(f): v["camera_height_median_m"] for f, v in floors.items()}
    loaded = [session.load(d) for d in ctx.sessions if d.is_dir()]
    r = frame.define(loaded, kfs, main[0]["alignment"], heights, cfg)
    (out / "frame.json").write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
    a = r["anchor"]
    where = (
        f"origin at the lift doors after the {a['poi_note']!r} tap on floor "
        f"{a['floor']}, +x towards {a['axis_taps']} taps "
        f"{a['axis_length_m']:.1f} m away"
        if a
        else "model frame kept (no anchor)"
    )
    return {**r, "summary": where}


def run_anchors(ctx: Context, cfg: TextAnchorConfig, out: Path) -> dict[str, Any]:
    import pycolmap

    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    root, names = features.image_names(kfs)
    rec = pycolmap.Reconstruction(str(ctx.stage_dir("reconstruct") / "model"))
    registered = {rec.image(i).name for i in rec.reg_image_ids()}
    order = sorted(range(len(kfs)), key=lambda i: (kfs[i].session, kfs[i].t_ns))
    by_session: dict[str, list[int]] = {}
    for i in order:
        if names[i] in registered:
            by_session.setdefault(kfs[i].session, []).append(i)
    every = (
        cfg.vlm_every_nth_keyframe if cfg.reader == "vlm" else cfg.every_nth_keyframe
    )
    chosen = [i for idx in by_session.values() for i in idx[::every]]
    turns = [features.upright_turns(np.asarray(kfs[i].T_A_Cgl)) for i in chosen]
    read = anchors.vlm_read if cfg.reader == "vlm" else anchors.ocr
    found = read([str(root / names[i]) for i in chosen], cfg, turns)
    lines = {names[i]: ls for i, ls in zip(chosen, found, strict=True)}
    anchors.write_lines(lines, out / "ocr.jsonl")
    obs = anchors.observations(rec, kfs, names, lines, cfg)
    in_model = anchors.build(obs, cfg)
    t = np.asarray(
        json.loads((ctx.stage_dir("frame") / "frame.json").read_text())[
            "T_M_from_model"
        ]
    )
    in_map = anchors.to_map(in_model, t)
    (out / "text_anchors.json").write_text(
        json.dumps({"anchors": [a.model_dump(mode="json") for a in in_map]}, indent=1)
        + "\n",
        encoding="utf-8",
    )
    views = anchors.best_views(in_model, obs, cfg)
    (out / "anchors.html").write_text(
        anchors.review_html(in_map, views), encoding="utf-8"
    )
    kinds = {k: sum(a.kind == k for a in in_map) for k in ("ROOM_CODE", "NAME")}
    kinds["GENERIC"] = len(in_map) - sum(kinds.values())
    lifted = sum(o.xyz is not None for o in obs)
    return {
        "ocr_keyframes": len(chosen),
        "views": len(obs),
        "views_lifted": lifted,
        "anchors": len(in_map),
        "by_kind": kinds,
        "summary": f"{len(in_map)} anchors ({kinds['ROOM_CODE']} room codes, "
        f"{kinds['NAME']} names, {kinds['GENERIC']} generic) from {len(obs)} views "
        f"on {len(chosen)} keyframes",
    }


def run_navgraph(ctx: Context, cfg: NavGraphConfig, out: Path) -> dict[str, Any]:
    import pycolmap

    from beliefnav_core.schemas import maps as m
    from beliefnav_core.schemas.maps import NavNodeKind, TextKind
    from beliefnav_core.text import normalise_text

    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    _, names = features.image_names(kfs)
    rdir = ctx.stage_dir("reconstruct")
    alignment = json.loads((rdir / "reconstruction.json").read_text())[0]["alignment"]
    fr_json = json.loads((ctx.stage_dir("frame") / "frame.json").read_text())
    t = np.asarray(fr_json["T_M_from_model"])
    floor_y = {int(f): y for f, y in fr_json["floor_y_m"].items()}
    rec = pycolmap.Reconstruction(str(rdir / "model"))
    by_name = dict(zip(names, kfs, strict=True))
    cams: dict[str, list] = {}
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        k = by_name[img.name]
        cams.setdefault(k.session, []).append(
            (k.t_ns, k.floor, frame.apply(t, img.projection_center()))
        )
    cam_y = {f: y + fr_json["camera_height_m"] for f, y in floor_y.items()}
    loaded = [session.load(d) for d in ctx.sessions if d.is_dir()]
    bridges = {
        s.meta.session_id
        for s in loaded
        if s.meta.kind == capture.SessionKind.STAIR_BRIDGE
    }
    grids, graphs = {}, {}
    for f in sorted(floor_y):
        paths = []
        for rows in cams.values():
            rows.sort(key=lambda r: r[0])
            p = np.array(
                [
                    c[[0, 2]]
                    for _, fl, c in rows
                    if fl == f and abs(c[1] - cam_y[f]) <= cfg.max_height_offset_m
                ]
            )
            if len(p) > 1:
                paths.append(p)
        grids[f] = navgraph.walkable(paths, cfg)
        np.savez_compressed(
            out / f"floor_{f}.npz",
            mask=grids[f].mask,
            origin=[grids[f].origin_x, grids[f].origin_z, grids[f].cell, floor_y[f]],
        )
        graphs[f] = navgraph.floor_graph(grids[f], f, floor_y[f], cfg)
    labels: dict[str, str] = {}
    # Where a tapped place really is: on the surface the camera faced.
    positions: dict[str, list[float]] = {}
    pts = np.array([p.xyz for p in rec.points3D.values()]).reshape(-1, 3)
    pts = (t[:3, :3] @ pts.T).T + t[:3, 3]
    dropped = []
    stairs = []
    for s in loaded:
        fl = session.floor_labels(s)
        ends = {}
        for a in s.annotations:
            kind = navgraph.TAP_KINDS.get(a.kind.value)
            if kind is None:
                continue
            try:
                p, k = frame.tap_in_map(s, a, kfs, alignment, t)
            except KeyError:  # the session's frame was left out of the join
                dropped.append({"session": s.meta.session_id, "kind": a.kind.value})
                continue
            f = fl[k] if fl[k] is not None else (a.floor or s.meta.start_floor)
            if a.kind == capture.AnnotationKind.STAIRS_END:
                # The floor is confirmed by the next FLOOR tap.
                nxt = [
                    x
                    for x in s.annotations
                    if x.kind == capture.AnnotationKind.FLOOR and x.t_ns > a.t_ns
                ]
                f = nxt[0].floor if nxt else None
            if f not in graphs:
                dropped.append({"session": s.meta.session_id, "kind": a.kind.value})
                continue
            nid = navgraph.attach(graphs[f], p[[0, 2]], kind, cfg)
            if nid is None:
                dropped.append({"session": s.meta.session_id, "kind": a.kind.value})
                continue
            labels[nid] = a.note or a.kind.value.replace("_", " ").lower()
            target = frame.tap_target(
                frame.tap_pose_in_map(s, a, kfs, alignment, t), pts, floor_y[f], cfg
            )
            if target is not None:
                positions[nid] = target.tolist()
            if s.meta.session_id in bridges and kind == NavNodeKind.STAIRS:
                ends[a.kind.value] = (nid, k, f)
        if "STAIRS_START" in ends and "STAIRS_END" in ends:
            (u, ku, fu), (v, kv, fv) = ends["STAIRS_START"], ends["STAIRS_END"]
            seg = s.poses[min(ku, kv) : max(ku, kv) + 1, :3, 3]
            climb = float(np.linalg.norm(np.diff(seg, axis=0), axis=1).sum())
            stairs.append((u, v, climb) if fu < fv else (v, u, climb))
    anchor_rows = json.loads(
        (ctx.stage_dir("anchors") / "text_anchors.json").read_text()
    )["anchors"]
    doors = 0
    for a in anchor_rows:
        if a["kind"] != TextKind.ROOM_CODE.value or a["floor"] not in graphs:
            continue
        nid = navgraph.attach(
            graphs[a["floor"]], [a["xyz"][0], a["xyz"][2]], NavNodeKind.DOOR, cfg
        )
        if nid is not None:
            labels[nid] = a["text_raw"]
            doors += 1
    # Cabin, office and lab plates without a room code. A plate beside a
    # room code names that room ("Dr. P Jayarekha (S-502)").
    plates = anchors.nameplates(
        [m.TextAnchor.model_validate(a) for a in anchor_rows], TextAnchorConfig()
    )
    named = 0
    for pl in plates:
        if pl["floor"] not in graphs:
            continue
        g = graphs[pl["floor"]]
        xz = np.array([pl["xyz"][0], pl["xyz"][2]])
        code = next(
            (
                nid
                for nid, lab in labels.items()
                if nid in g.nodes
                and g.nodes[nid]["kind"] == NavNodeKind.DOOR
                and np.linalg.norm(g.nodes[nid]["xz"] - xz) <= cfg.attach_max_m
                and re.search(TextAnchorConfig().room_code_pattern, normalise_text(lab))
            ),
            None,
        )
        if code is not None:
            labels[code] = f"{pl['label']} ({labels[code]})"
        else:
            nid = navgraph.attach(g, xz, NavNodeKind.DOOR, cfg)
            if nid is None:
                continue
            labels[nid] = pl["label"]
        named += 1
    floors = [graphs[f] for f in sorted(graphs)]
    joined = sum(navgraph.join_pieces(g, cfg) for g in floors)
    nav = navgraph.to_schema(floors, stairs, "draft", "draft", cfg)
    (out / "nav_graph.json").write_text(nav.model_dump_json(indent=1) + "\n")
    (out / "labels.json").write_text(json.dumps(labels, indent=1) + "\n")
    (out / "positions.json").write_text(json.dumps(positions, indent=1) + "\n")
    figs = navgraph.plot(floors, grids, labels)
    (out / "nav_graph.html").write_text(
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Navigation graph</title></head><body>"
        + "".join(
            f"<h2>{t_}</h2><img alt='{t_}' src='data:image/png;base64,{b}'>"
            for t_, b in figs
        )
        + "</body></html>\n"
    )
    walk = sum(e.length_m for e in nav.edges if e.floor_change == 0)
    return {
        "nodes": len(nav.nodes),
        "edges": len(nav.edges),
        "walk_m": walk,
        "stairs_edges": len(stairs),
        "doors": doors,
        "nameplates": named,
        "taps_not_attached": dropped,
        "pieces_joined": joined,
        "summary": f"{len(nav.nodes)} nodes, {len(nav.edges)} edges, {walk:.0f} m of "
        f"corridor on {len(floors)} floors, {len(stairs)} stairs edges, {doors} doors, "
        f"{named} name plates, "
        f"{len(dropped)} taps not attached",
    }


def _trials(cfg: LocalizabilityConfig, alignment: dict, t: np.ndarray) -> list:
    """Held-out queries of an aliasing run, judged, at their true pose in M."""
    from beliefnav_core import frames as fr
    from beliefnav_core.config import AliasingConfig, LocalizationConfig
    from beliefnav_core.paths import data_root
    from beliefnav_map import aliasing

    if cfg.results is None or cfg.truth_session is None:
        return []
    results = aliasing.read_results(data_root() / cfg.results)
    loc, acfg = LocalizationConfig(), AliasingConfig()
    labels = aliasing.place_labels(results, loc, acfg, None)
    a_from_model = np.asarray(alignment["sessions"][cfg.truth_session]["A_from_M"])
    m_from_a = t @ np.linalg.inv(a_from_model)
    trials = []
    for sess in sorted({r.session for r in results}):
        idx = sorted(
            (i for i, r in enumerate(results) if r.session == sess),
            key=lambda i: results[i].t_ns,
        )
        rs = [results[i] for i in idx]
        labs = [labels[i] for i in idx]
        truth = aliasing.truth_alignments(rs, labs, loc, acfg)
        for r, lab, t_ma in zip(rs, labs, truth, strict=True):
            if t_ma is None or lab == "unchecked":
                continue
            cam = m_from_a @ t_ma @ fr.cv_from_gl(np.asarray(r.T_A_Cgl).reshape(4, 4))
            trials.append(
                localizability.Trial(
                    session=sess,
                    floor=r.floor,
                    xz=cam[[0, 2], 3],
                    heading=localizability.heading_of(cam[:3, :3]),
                    success=lab == "right",
                )
            )
    return trials


def run_localizability(
    ctx: Context, cfg: LocalizabilityConfig, out: Path
) -> dict[str, Any]:
    import pycolmap

    from beliefnav_core.config import ActiveConfig
    from beliefnav_core.schemas import maps as m

    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    _, names = features.image_names(kfs)
    by_name = dict(zip(names, kfs, strict=True))
    rdir = ctx.stage_dir("reconstruct")
    alignment = json.loads((rdir / "reconstruction.json").read_text())[0]["alignment"]
    fr_json = json.loads((ctx.stage_dir("frame") / "frame.json").read_text())
    t = np.asarray(fr_json["T_M_from_model"])
    rec = pycolmap.Reconstruction(str(rdir / "model"))
    track_len = {pid: p.track.length() for pid, p in rec.points3D.items()}
    views = []
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        k = by_name[img.name]
        r_w_c = t[:3, :3] @ img.cam_from_world().rotation.matrix().T
        c = frame.apply(t, img.projection_center())
        n = sum(
            1
            for p in img.points2D
            if p.has_point3D() and track_len[p.point3D_id] >= cfg.min_track_length
        )
        views.append(
            localizability.View(
                k.id, k.floor, c[[0, 2]], localizability.heading_of(r_w_c), n
            )
        )
    fdir = ctx.stage_dir("features")
    desc = np.load(fdir / "global.npy")
    ids = json.loads((fdir / "global_ids.json").read_text())
    reg = {v.keyframe for v in views}
    keep = [i for i, kid in enumerate(ids) if kid in reg]
    mu, comp = localizability.pca(desc[keep], cfg.descriptor_dim)
    red = localizability.reduce(desc[keep], mu, comp)
    desc64 = {ids[i]: red[j] for j, i in enumerate(keep)}
    np.savez_compressed(out / "pca.npz", mean=mu, components=comp)
    nav = m.NavGraph.model_validate_json(
        (ctx.stage_dir("navgraph") / "nav_graph.json").read_bytes()
    )
    anchors = [
        m.TextAnchor.model_validate(a)
        for a in json.loads(
            (ctx.stage_dir("anchors") / "text_anchors.json").read_text()
        )["anchors"]
    ]
    trials = _trials(cfg, alignment, t)
    sset, rep = localizability.build(
        nav,
        anchors,
        views,
        desc64,
        trials,
        fr_json["camera_height_m"],
        ActiveConfig().heading_bins,
        cfg,
    )
    (out / "view_signatures.json").write_text(sset.model_dump_json(indent=1) + "\n")
    loc_rows = rep.pop("rows")
    (out / "localizability.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in loc_rows)
    )
    (out / "localizability.html").write_text(localizability.figure(nav, loc_rows))
    (out / "localizability.json").write_text(json.dumps(rep, indent=1) + "\n")
    ho = rep.get("held_out", {})
    held = (
        f"; held-out Brier {ho['brier']:.3f} (constant {ho['brier_constant']:.3f}), "
        f"ECE {ho['ece']:.3f} on {ho['trials']} trials"
        if ho
        else ""
    )
    return {
        **{k: v for k, v in rep.items() if k != "logistic"},
        "summary": f"{rep['signatures']} signatures, {rep['empirical_bins']} bins "
        f"from {rep['trials']} held-out trials{held}",
    }


def run_pois(ctx: Context, cfg: PoiProposalConfig, out: Path) -> dict[str, Any]:
    """POI proposals v0 (D-0119): written for review only; publish and the
    navigation graph never read them."""
    import pycolmap

    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    root, names = features.image_names(kfs)
    rdir = ctx.stage_dir("reconstruct")
    alignment = json.loads((rdir / "reconstruction.json").read_text())[0]["alignment"]
    t = np.asarray(
        json.loads((ctx.stage_dir("frame") / "frame.json").read_text())[
            "T_M_from_model"
        ]
    )
    rec = pycolmap.Reconstruction(str(rdir / "model"))
    registered = {rec.image(i).name for i in rec.reg_image_ids()}
    order = sorted(range(len(kfs)), key=lambda i: (kfs[i].session, kfs[i].t_ns))
    by_session: dict[str, list[int]] = {}
    for i in order:
        if names[i] in registered:
            by_session.setdefault(kfs[i].session, []).append(i)
    chosen = [i for idx in by_session.values() for i in idx[:: cfg.every_nth_keyframe]]
    turns = [features.upright_turns(np.asarray(kfs[i].T_A_Cgl)) for i in chosen]
    found = pois.detect([str(root / names[i]) for i in chosen], cfg, turns)
    dets = pois.lift(
        rec, kfs, names, {names[i]: f for i, f in zip(chosen, found, strict=True)}, cfg
    )
    (out / "detections.jsonl").write_text(pois.as_rows(dets))
    proposals = pois.to_map(pois.cluster(dets, cfg), t)
    anchor_rows = json.loads(
        (ctx.stage_dir("anchors") / "text_anchors.json").read_text()
    )["anchors"]
    proposals, plates = pois.drop_plates(proposals, anchor_rows, cfg)
    taps = []
    for s in (session.load(d) for d in ctx.sessions if d.is_dir()):
        fl = session.floor_labels(s)
        for a in s.annotations:
            if a.kind != capture.AnnotationKind.POI:
                continue
            try:
                p, k = frame.tap_in_map(s, a, kfs, alignment, t)
            except KeyError:
                continue
            taps.append({"note": a.note, "floor": fl[k], "xyz": p.tolist()})
    rec_ = pois.recall(proposals, taps, cfg)
    by_label = dict(Counter(p["label"] for p in proposals))
    summary = {"by_label": by_label, "recall": rec_, "plates_dropped": plates}
    (out / "pois.json").write_text(
        json.dumps({"status": pois.PROPOSED, "proposals": proposals}, indent=1) + "\n"
    )
    (out / "pois.html").write_text(pois.review_html(proposals, summary))
    return {
        "keyframes": len(chosen),
        "detections": len(dets),
        "detections_lifted": sum(d.xyz is not None for d in dets),
        "proposals": len(proposals),
        **summary,
        "summary": f"{len(proposals)} proposals from {len(dets)} detections on "
        f"{len(chosen)} keyframes; scan taps found {rec_['found']} of {rec_['taps']}",
    }


def run_video_keyframes(
    ctx: Context, cfg: VideoKeyframeConfig, out: Path
) -> dict[str, Any]:
    kept, stats = [], []
    for v in ctx.sessions:
        k, st = video.select(v, cfg, out)
        kept += k
        stats.append(st)
    keyframes.write(kept, out / "keyframes.jsonl")
    frames = sum(x["video_frames"] for x in stats)
    return {
        "sessions": stats,
        "keyframes": len(kept),
        "summary": f"{len(kept)} keyframes from {frames} video frames (no poses)",
    }


def _rules(ctx: Context) -> dict[tuple[int, int], str]:
    rows = (ctx.stage_dir("pairs") / "pairs.jsonl").read_text().splitlines()
    return {(r["i"], r["j"]): r["rule"] for r in map(json.loads, filter(None, rows))}


def run_matches(ctx: Context, cfg: MatchConfig, out: Path) -> dict[str, Any]:
    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    _, names = features.image_names(kfs)
    local = ctx.stage_dir("features") / "local.h5"
    if cfg.seed_matches:
        # Pairs matched earlier with the same features are not matched again.
        from beliefnav_core.paths import data_root

        shutil.copy(data_root() / cfg.seed_matches, out / "matches.h5")
    m = matching.match(ctx.stage_dir("pairs") / "pairs.txt", local, cfg, out)
    stats = matching.gate(kfs, names, _rules(ctx), local, m, cfg, out)
    return {
        **stats,
        "summary": f"{stats['pairs_kept']} of {stats['pairs_in']} pairs kept; "
        f"VIO gate rejected {stats['rejected']} of {stats['checked']} loop "
        "closures",
    }


def run_reconstruct(
    ctx: Context, cfg: ReconstructionConfig, out: Path
) -> dict[str, Any]:
    kfs = keyframes.read(ctx.stage_dir("keyframes") / "keyframes.jsonl")
    root, names = features.image_names(kfs)
    pairs_txt = ctx.stage_dir("matches") / "pairs_gated.txt"
    if cfg.exclude_frames:
        # Broken tracks are left out with every pair that touches them.
        keep = [i for i, k in enumerate(kfs) if k.frame not in cfg.exclude_frames]
        kept = {names[i] for i in keep}
        kfs, names = [kfs[i] for i in keep], [names[i] for i in keep]
        lines = pairs_txt.read_text(encoding="utf-8").splitlines()
        pairs_txt = out / "pairs_kept.txt"
        pairs_txt.write_text(
            "".join(
                line + "\n"
                for line in lines
                if line and all(n in kept for n in line.split())
            ),
            encoding="utf-8",
        )
    r = reconstruct.reconstruct(
        kfs,
        root,
        names,
        ctx.stage_dir("features") / "local.h5",
        ctx.stage_dir("matches") / "matches.h5",
        pairs_txt,
        cfg,
        out,
        {d.name.removeprefix("session_"): session.wifi(d) for d in ctx.sessions},
        frozenset(_bridges(ctx)),
    )
    comps = r["components"]
    main = comps[0]
    if main["alignment"]["aligned"]:
        frame = (
            f"aligned to ARCore, gravity error median "
            f"{main['gravity_err_deg_median']:.2f} deg"
        )
    else:
        frame = "not aligned (no poses)"
    return {
        "excluded_frames": list(cfg.exclude_frames),
        "components": [{k: v for k, v in c.items() if k != "cameras"} for c in comps],
        "summary": f"{len(comps)} model(s); largest {main['images']} of "
        f"{len(kfs)} keyframes, {main['points']} points, reprojection median "
        f"{main['reprojection_px_median']:.2f} px; {frame}",
    }


def default_stages() -> list[Stage]:
    return [
        Stage("validate", run_validate, ValidatorConfig()),
        Stage("keyframes", run_keyframes, KeyframeConfig(), deps=("validate",)),
        *_shared_stages(),
        Stage("qa", run_qa, QAConfig(), deps=("keyframes", "reconstruct")),
        Stage(
            "frame", run_frame, FrameConfig(), deps=("keyframes", "reconstruct", "qa")
        ),
        Stage(
            "anchors",
            run_anchors,
            TextAnchorConfig(),
            deps=("keyframes", "reconstruct", "frame"),
            version=3,  # the vision-language plate reader
        ),
        Stage(
            "navgraph",
            run_navgraph,
            NavGraphConfig(),
            deps=("keyframes", "reconstruct", "frame", "anchors"),
            version=4,  # tapped places on the surface the camera faced
        ),
        Stage(
            "pois",
            run_pois,
            PoiProposalConfig(),
            deps=("keyframes", "reconstruct", "frame", "anchors"),
            version=2,  # proposals on wall plates dropped
        ),
        Stage(
            "localizability",
            run_localizability,
            LocalizabilityConfig(),
            version=2,  # writes the L(n, b) figure
            deps=(
                "keyframes",
                "features",
                "reconstruct",
                "frame",
                "anchors",
                "navgraph",
            ),
        ),
    ]


def video_stages(cfg: VideoKeyframeConfig | None = None) -> list[Stage]:
    """A plain video: keyframes by sharpness, then the same stages."""
    return [
        Stage("keyframes", run_video_keyframes, cfg or VideoKeyframeConfig()),
        *_shared_stages(),
    ]


def _shared_stages() -> list[Stage]:
    return [
        Stage("features", run_features, FeatureConfig(), deps=("keyframes",)),
        Stage(
            "pairs",
            run_pairs,
            PairConfig(),
            deps=("keyframes", "features"),
            version=5,  # climbs and bridge pairs gated; cross-frame top-k (D-0122)
        ),
        Stage(
            "matches",
            run_matches,
            MatchConfig(),
            deps=("keyframes", "features", "pairs"),
        ),
        Stage(
            "reconstruct",
            run_reconstruct,
            ReconstructionConfig(),
            deps=("keyframes", "features", "matches"),
            version=2,  # bridge climbs from the flat floor part (D-0125)
        ),
    ]


def override(stages: list[Stage], changes: dict[str, dict[str, Any]]) -> list[Stage]:
    """Stages with some config fields changed, as ``{stage: {field: value}}``.
    Each changed config is validated, so an unknown stage or field fails."""
    names = {s.name for s in stages}
    unknown = set(changes) - names
    if unknown:
        raise ValueError(f"unknown stages {sorted(unknown)}; known {sorted(names)}")
    return [
        replace(
            s,
            config=type(s.config).model_validate(
                {**s.config.model_dump(), **changes[s.name]}
            ),
        )
        if s.name in changes
        else s
        for s in stages
    ]


def pipeline() -> Pipeline:
    return Pipeline(default_stages())
