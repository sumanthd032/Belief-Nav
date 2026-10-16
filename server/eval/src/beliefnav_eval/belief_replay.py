"""S6.4 belief replay (D-0108): the E-06-04 fixes of the PJ floor 5 and 6 maps
fed through the phone's belief engine, against the localizer alone.

The engine runs exactly as on the phone, through the Kotlin replay runner
(D-0023). Its inputs are built from the recorded data:
- a minimal bundle: one nav graph per floor from the map's camera path, no
  text anchors, no view signatures (so no look-alike twins; every place gets
  the default detection rate);
- ``p_correct`` from a logistic calibrator on the fix's inliers and gravity
  error, fitted on one query session and applied to the other (two folds);
- the event log: the session's ARCore poses, one request per E-06-04 query
  with both maps' fixes as the server response, and ground truth.

Ground truth is ARCore carried into the floor 5 map by a heading and offset
fitted to the right-place fixes within the path window around each query
(the E-06-04 place labels). The truth therefore leans on fixes the engine
also sees; it is the same reference that labelled E-06-04.

Floor maps keep their own frames (D-0107). Floor 6 is shifted so its cameras
sit one storey above floor 5's, which is all the engine needs to tell the
floors apart; nothing here crosses between floors.

Run from ``server/`` (needs the replay runner and E-06-04's results):
    uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.belief_replay --out ~/bn-data/experiments/E-06-06
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.calibration import LogisticCalibrator
from beliefnav_core.calibration.intervals import wilson_interval
from beliefnav_core.calibration.metrics import ece
from beliefnav_core.config import (
    AliasingConfig,
    BeliefConfig,
    Config,
    LocalizationConfig,
)
from beliefnav_core.paths import data_root
from beliefnav_core.schemas import SCHEMA_VERSION, api
from beliefnav_core.schemas import eventlog as ev
from beliefnav_core.schemas import maps as m
from beliefnav_eval import metrics, runs
from beliefnav_eval.engine import Engine
from beliefnav_map.aliasing import (
    Fix,
    QueryResult,
    _map_pose,
    choose,
    fit_heading,
    place_labels,
    read_results,
)

NS = 1_000_000_000


class BeliefReplayConfig(Config):
    """Every number of the belief replay; localization thresholds come from
    ``LocalizationConfig`` and the truth fit from ``AliasingConfig``."""

    query_floor: int = 5
    # ARCore poses sent to the engine; query frames are always added.
    ar_pose_period_s: float = 0.1
    # Server round trip assumed for every query (the T5 campus median order).
    latency_s: float = 0.5
    # Nav graph from each map's camera path.
    nav_spacing_m: float = 2.0
    nav_max_edge_m: float = 5.0
    corridor_width_m: float = 3.0
    eye_height_m: float = 1.5
    # Mean localizability written on the edges; nothing on the phone reads it
    # in this replay (no signatures).
    edge_localizability: float = 0.5
    # Vertical gap put between the two floor maps.
    storey_m: float = 3.6
    # Lower bounds of the reported fix sd, in case a fold's residuals are tiny.
    min_pos_sd_m: float = 0.05
    min_rot_sd_deg: float = 0.5
    # Unused here (no OCR or floor answers), but required in the bundle.
    ocr_eps_read: float = 0.05
    ocr_eps_mis: float = 0.01
    ece_bins: int = 10
    taus: tuple[float, ...] = (0.5, 0.8, 0.9, 0.95, 0.97, 0.99)


# Truth


def truth_alignments(
    rs: list[QueryResult], labels: list[str], loc, acfg: AliasingConfig
) -> list[np.ndarray | None]:
    """Per query of one session (time order): T_{M<-A} from the right-place
    fixes within the path window, or None where too few support it."""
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


def fix_pose(f: Fix, lift: float) -> np.ndarray:
    """T_{M<-C_cv} of a fix, raised by ``lift`` metres."""
    t = fr.se3_inverse(np.vstack([np.asarray(f.cam_from_map), [0, 0, 0, 1]]))
    t[1, 3] += lift
    return t


def fix_rows(
    rs: list[QueryResult], truth: list[np.ndarray | None], lifts, loc, acfg
) -> list[dict]:
    """One row per returned fix with its features and, where the truth is
    known, whether it is right (floor and within the place tolerance) and its
    position and yaw residuals."""
    rows = []
    for k, r in enumerate(rs):
        t_ma = truth[k]
        cam_a = fr.cv_from_gl(np.asarray(r.T_A_Cgl).reshape(4, 4))
        for f in r.fixes:
            if f.cam_from_map is None or f.inliers < loc.min_inliers:
                continue
            row = {"k": k, "fix": f, "pose": fix_pose(f, lifts[f.floor]), "y": None}
            if t_ma is not None:
                true_cam = t_ma @ cam_a
                if f.floor != r.floor:
                    row["y"] = 0.0
                else:
                    d = np.linalg.norm(row["pose"][:3, 3] - true_cam[:3, 3])
                    row["y"] = float(d <= acfg.place_tolerance_m)
                    if row["y"]:
                        row["pos_err"] = row["pose"][:3, 3] - true_cam[:3, 3]
                        row["yaw_err"] = fr.wrap_angle(
                            fr.yaw_of(row["pose"][:3, :3]) - fr.yaw_of(true_cam[:3, :3])
                        )
            rows.append(row)
    return rows


def features(rows: list[dict]) -> np.ndarray:
    return np.array(
        [[math.log(r["fix"].inliers), r["fix"].gravity_err_deg] for r in rows]
    )


# Bundle


def nav_graph(floor_cams: dict[int, np.ndarray], cfg, version: str) -> m.NavGraph:
    """Nodes every ``nav_spacing_m`` along each map's camera path (time
    order), joined in order; gaps longer than ``nav_max_edge_m`` stay open."""
    nodes, edges = [], []
    for floor, cams in sorted(floor_cams.items()):
        kept = [cams[0]]
        for c in cams[1:]:
            if np.linalg.norm(c - kept[-1]) >= cfg.nav_spacing_m:
                kept.append(c)
        ids = []
        for i, c in enumerate(kept):
            nid = f"F{floor}-{i:04d}"
            ids.append(nid)
            xyz = [float(c[0]), float(c[1] - cfg.eye_height_m), float(c[2])]
            nodes.append(m.NavNode(id=nid, floor=floor, xyz=xyz, kind="CORRIDOR"))
        for i in range(1, len(kept)):
            d = float(np.linalg.norm(kept[i] - kept[i - 1]))
            if d > cfg.nav_max_edge_m:
                continue
            edges.append(
                m.NavEdge(
                    id=f"E{floor}-{i:04d}",
                    u=ids[i - 1],
                    v=ids[i],
                    length_m=d,
                    accessible=True,
                    width_m=cfg.corridor_width_m,
                    floor_change=0,
                    kind="WALK",
                    L_mean=cfg.edge_localizability,
                )
            )
    return m.NavGraph(
        schema_version=SCHEMA_VERSION,
        building_id="pj",
        map_version=version,
        floors=sorted(floor_cams),
        nodes=nodes,
        edges=edges,
    )


def write_bundle(out: Path, floor_cams, cfg) -> tuple[str, m.NavGraph]:
    tag = hashlib.sha256(
        b"".join(c.tobytes() for _, c in sorted(floor_cams.items()))
    ).hexdigest()[:8]
    version = f"pj_f56_replay-{tag}"
    nav = nav_graph(floor_cams, cfg, version)
    files = {
        "nav_graph.json": nav,
        "text_anchors.json": m.TextAnchorSet(
            schema_version=SCHEMA_VERSION,
            building_id="pj",
            map_version=version,
            anchors=[],
        ),
        "calibration_client.json": m.ClientCalibration(
            schema_version=SCHEMA_VERSION,
            map_version=version,
            calibrator_version="e06-06-logistic",
            ocr_eps_read=cfg.ocr_eps_read,
            ocr_eps_mis=cfg.ocr_eps_mis,
        ),
    }
    text = {n: json.dumps(f.to_json_dict(), indent=1) + "\n" for n, f in files.items()}
    out.mkdir(parents=True, exist_ok=True)
    for n, t in text.items():
        (out / n).write_text(t, encoding="utf-8")
    manifest = m.BundleManifest(
        schema_version=SCHEMA_VERSION,
        building_id="pj",
        map_version=version,
        created_at=datetime.now(UTC),
        floors=sorted(floor_cams),
        files={n: hashlib.sha256(t.encode()).hexdigest() for n, t in text.items()},
        size_bytes=sum(len(t.encode()) for t in text.values()),
    )
    (out / "manifest.json").write_text(
        json.dumps(manifest.to_json_dict(), indent=1) + "\n", encoding="utf-8"
    )
    return version, nav


def map_cameras(run_dir: Path) -> np.ndarray:
    """Camera centres of an aligned floor map, in capture order."""
    import pycolmap

    rec = pycolmap.Reconstruction(str(run_dir / "stages/reconstruct/model"))
    imgs = sorted(rec.images.values(), key=lambda i: int(Path(i.name).stem))
    return np.array([i.projection_center() for i in imgs])


def nearest_node(nav: m.NavGraph, floor: int, p: np.ndarray) -> str:
    best = min(
        (n for n in nav.nodes if n.floor == floor),
        key=lambda n: (n.xyz[0] - p[0]) ** 2 + (n.xyz[2] - p[2]) ** 2,
    )
    return best.id


# Event log


def session_events(
    sess_dir: Path,
    rs: list[QueryResult],
    rows: list[dict],
    p: np.ndarray,
    truth: list[np.ndarray | None],
    nav: m.NavGraph,
    version: str,
    cov6: np.ndarray,
    cfg: BeliefReplayConfig,
    loc: LocalizationConfig,
) -> list:
    from beliefnav_map import session as sm

    s = sm.load(sess_dir)
    queries = {r.t_ns for r in rs}
    period = round(cfg.ar_pose_period_s * NS)
    events: list[tuple[int, int, object]] = []
    seq = iter(range(10**9))

    def add(e):
        events.append((e.t_ns, next(seq), e))

    t0 = int(s.t_ns[0])
    add(
        ev.SessionStart(
            t_ns=t0,
            schema_version=SCHEMA_VERSION,
            session_id=sess_dir.name.removeprefix("session_"),
            mode=ev.SessionMode.STUDY,
            device="replay",
            app_version="e06-06",
            map_version=version,
        )
    )
    last = None
    for t, ok, pose in zip(s.t_ns, s.tracking, s.poses, strict=True):
        t = int(t)
        if t not in queries and last is not None and t - last < period:
            continue
        last = t
        add(
            ev.ArPose(
                t_ns=t,
                T_A_Cgl=fr.to_row_major(pose),
                tracking="TRACKING" if ok else "PAUSED",
            )
        )
    by_k: dict[int, list[tuple[dict, float]]] = {}
    for row, pc in zip(rows, p, strict=True):
        by_k.setdefault(row["k"], []).append((row, float(pc)))
    lat = round(cfg.latency_s * NS)
    for k, r in enumerate(rs):
        if truth[k] is not None:
            add(
                ev.GroundTruth(
                    t_ns=r.t_ns,
                    source=ev.TruthSource.SURVEYED,
                    floor=r.floor,
                    T_M_A=fr.to_row_major(truth[k]),
                )
            )
        rid = UUID(int=k + 1)
        add(
            ev.LocalizeSent(
                t_ns=r.t_ns,
                request_id=rid,
                priority=api.Priority.NORMAL,
                frame_t_ns=r.t_ns,
                T_A_Cgl=list(r.T_A_Cgl),
            )
        )
        hyps = []
        for row, pc in sorted(by_k.get(k, []), key=lambda x: -x[1]):
            if pc < loc.min_p_correct:
                continue
            f = row["fix"]
            hyps.append(
                api.LocalizeHypothesis(
                    T_M_Ccv=fr.to_row_major(row["pose"]),
                    cov6=[float(v) for v in cov6.reshape(36)],
                    floor=f.floor,
                    place_node=nearest_node(nav, f.floor, row["pose"][:3, 3]),
                    inliers=f.inliers,
                    inlier_ratio=0.0,
                    retrieval_sim=0.0,
                    alias_margin=0.0,
                    reproj_px=0.0,
                    p_correct=round(pc, 6),
                )
            )
        add(
            ev.LocalizeResult(
                t_ns=r.t_ns + lat,
                request_id=rid,
                http_status=200,
                rtt_ms=cfg.latency_s * 1000,
                response=api.LocalizeResponse(
                    request_id=rid,
                    map_version=version,
                    latency_ms=api.LocalizeLatency(
                        retrieval=0, matching=0, pnp=0, total=cfg.latency_s * 1000
                    ),
                    hypotheses=hyps[: loc.max_hypotheses],
                    reason=None if hyps else api.EmptyReason.NO_OVERLAP,
                ),
            )
        )
    end = int(s.t_ns[-1])
    add(ev.SessionEnd(t_ns=end, reason="replay"))
    return [e for *_, e in sorted(events, key=lambda x: (x[0], x[1]))]


# Run


def residual_cov(rows: list[dict], cfg: BeliefReplayConfig) -> np.ndarray:
    """cov6 from the right fixes' residuals against the truth."""
    pos = np.array([r["pos_err"] for r in rows if r.get("pos_err") is not None])
    yaw = np.array([r["yaw_err"] for r in rows if r.get("yaw_err") is not None])
    sd_p = max(cfg.min_pos_sd_m, float(np.sqrt(np.mean(pos**2))))
    sd_r = max(math.radians(cfg.min_rot_sd_deg), float(np.sqrt(np.mean(yaw**2))))
    return np.diag([sd_p**2] * 3 + [sd_r**2] * 3)


def integrity_row(i: metrics.Integrity) -> dict:
    return {
        "tau": i.tau,
        "ticks": i.ticks,
        "availability": i.availability,
        "misleading": i.misleading,
        "misleading_ci95": list(i.misleading_ci),
        "wrong_floor": i.wrong_floor,
    }


def run(results_path: Path, out: Path, cfg: BeliefReplayConfig) -> dict:
    loc, acfg = LocalizationConfig(), AliasingConfig()
    meta = json.loads((results_path.parent / "metrics.json").read_text())
    maps = {int(f): Path(p) for f, p in meta["maps"].items()}
    results = read_results(results_path)
    labels = place_labels(results, loc, acfg, None)

    cams = {f: map_cameras(p) for f, p in maps.items()}
    base_y = float(np.median(cams[cfg.query_floor][:, 1]))
    lifts = {
        f: (f - cfg.query_floor) * cfg.storey_m - (float(np.median(c[:, 1])) - base_y)
        for f, c in cams.items()
    }
    lifted = {f: c + np.array([0.0, lifts[f], 0.0]) for f, c in cams.items()}
    version, nav = write_bundle(out / "bundle", lifted, cfg)

    sessions = sorted({r.session for r in results})
    per: dict[str, dict] = {}
    for s in sessions:
        idx = sorted(
            (i for i, r in enumerate(results) if r.session == s),
            key=lambda i: results[i].t_ns,
        )
        rs = [results[i] for i in idx]
        labs = [labels[i] for i in idx]
        truth = truth_alignments(rs, labs, loc, acfg)
        per[s] = {
            "rs": rs,
            "truth": truth,
            "rows": fix_rows(rs, truth, lifts, loc, acfg),
        }

    doc: dict = {
        "configs": {
            "replay": cfg.model_dump(mode="json"),
            "localization": loc.model_dump(mode="json"),
            "aliasing": acfg.model_dump(mode="json"),
            "belief": BeliefConfig().model_dump(mode="json"),
        },
        "map_version": version,
        "lifts_m": lifts,
        "folds": {},
    }
    all_results = []
    for test in sessions:
        train = [s for s in sessions if s != test]
        tr = [r for s in train for r in per[s]["rows"] if r["y"] is not None]
        cal = LogisticCalibrator.fit(features(tr), [r["y"] for r in tr])
        cov6 = residual_cov(tr, cfg)
        te = per[test]["rows"]
        p = cal.predict(features(te)) if te else np.zeros(0)
        lab = [(pc, r["y"]) for pc, r in zip(p, te, strict=True) if r["y"] is not None]
        pv, yv = np.array([x[0] for x in lab]), np.array([x[1] for x in lab])
        events = session_events(
            data_root() / "sessions" / f"session_{test}",
            per[test]["rs"],
            te,
            p,
            per[test]["truth"],
            nav,
            version,
            cov6,
            cfg,
            loc,
        )
        (out / "logs").mkdir(parents=True, exist_ok=True)
        (out / "logs" / f"{test}.jsonl").write_text(
            "".join(e.model_dump_json(exclude_none=True) + "\n" for e in events)
        )
        belief = BeliefConfig()
        b = belief.model_copy(
            update={"commit": belief.commit.model_copy(update={"min_weight": 0.0})}
        )
        with Engine(
            out / "bundle", {"belief": b.model_dump(mode="json")}, prompts=False
        ) as eng:
            res = runs.run_open_loop(eng, events, test)
        all_results.append(res)
        (out / "logs" / f"{test}.ticks.jsonl").write_text(
            "".join(json.dumps(asdict(t)) + "\n" for t in res.ticks)
        )
        doc["folds"][test] = {
            "calibrator": cal.to_dict(),
            "cov6_sd": [
                float(math.sqrt(cov6[0, 0])),
                math.degrees(math.sqrt(cov6[3, 3])),
            ],
            "test_fixes": len(lab),
            "test_right_share": float(yv.mean()) if len(yv) else None,
            "test_ece": float(ece(pv, yv, cfg.ece_bins)) if len(yv) else None,
            "ticks": len(res.ticks),
            "integrity": [integrity_row(metrics.integrity([res], t)) for t in cfg.taus],
        }
    doc["pooled"] = [integrity_row(metrics.integrity(all_results, t)) for t in cfg.taus]
    # Localizer alone over the same ticks' queries: E-06-04's labels.
    known = [lab for lab in labels if lab in ("right", "wrong_place", "wrong_floor")]
    wrong = sum(lab != "right" for lab in known)
    doc["localizer_alone"] = {
        "fixes_judged": len(known),
        "misleading": wrong / len(known),
        "misleading_ci95": list(wilson_interval(wrong, len(known))),
        "wrong_floor": sum(lab == "wrong_floor" for lab in known) / len(known),
    }
    (out / "metrics.json").write_text(json.dumps(doc, indent=2) + "\n")
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--results",
        type=Path,
        default=data_root() / "experiments" / "E-06-04" / "results.jsonl",
    )
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    doc = run(args.results.expanduser(), args.out.expanduser(), BeliefReplayConfig())
    print(
        json.dumps({"pooled": doc["pooled"], "alone": doc["localizer_alone"]}, indent=1)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
