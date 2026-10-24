"""Server fixes on capture sessions (S10.2 inputs, docs/06 §6.2, docs/10).

Frames of recorded sessions go through the server pipeline the way the
phone sends them: one query per routine period, only frames that pass the
phone's frame gate (tracking, turn rate, pitch), at the routine query size.
Every query, its answer and every candidate before the ``p_correct`` cut go
to ``fixes.jsonl``; they are the replay inputs for the belief (S10.2,
Step 11) and a calibration test on walks the map never saw.

A first pass carries ARCore into M by a heading and offset fitted (RANSAC)
to the other queries' top fixes within a window of path around each query
(its own fix left out) and writes these poses to ``OUT/prior`` as priors.
``ground_truth --refine`` registers those frames on the map's own points at
full resolution near the prior (the truth of D-0148); a second pass with
``--truth`` judges every answer against it. A candidate is correct on the
floor from the operator's Set floor taps where the session has them, else
from the ARCore height (the start floor plus whole storeys climbed; stairs
only, a lift ride breaks it), and within ``correct_m`` and
``correct_deg`` of the truth. Queries on a stair flight (between the Stairs
start and Stairs end taps) get no floor verdict. Queries without truth count
for the floor figures only.

Run from ``server/`` with the GPU environment:
    uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.session_fixes --map MAP_VERSION_DIR \\
        --out DIR SESSION_DIR...
    ... python -m beliefnav_eval.ground_truth --refine DIR/prior --map MAP \\
        --out DIR/truth
    ... python -m beliefnav_eval.session_fixes --map MAP --out DIR \\
        --truth DIR/truth SESSION_DIR...
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.calibration.metrics import ece
from beliefnav_core.config import Config, DecisionConfig, QueryConfig


class SessionFixesConfig(Config):
    """Query selection and the reference used to judge the answers."""

    period_s: float = DecisionConfig().routine_query_period_s
    max_angular_speed_deg_s: float = QueryConfig().max_angular_speed_deg_s
    max_abs_pitch_deg: float = QueryConfig().max_abs_pitch_deg
    query_width_px: int = 640
    jpeg_quality: int = 90
    # Reference pose: heading and offset of ARCore onto the top fixes within
    # this much path on either side, RANSAC inliers within ransac_tol_m.
    window_m: float = 30.0
    ransac_tol_m: float = 1.0
    ransac_iterations: int = 200
    min_support: int = 5
    # A candidate is correct within these of the reference (the loosest
    # threshold of the harness, docs/07 §3.2).
    correct_m: float = 1.0
    correct_deg: float = 10.0
    ece_bins: int = 10
    seed: int = 0


def load_session(sdir: Path) -> tuple[dict, list[dict], list[dict]]:
    """session.json, every frame row (time order) and the annotations."""
    meta = json.loads((sdir / "session.json").read_text())
    rows = [
        json.loads(line)
        for line in (sdir / "frames.jsonl").read_text().splitlines()
        if line.strip()
    ]
    rows.sort(key=lambda r: r["t_ns"])
    ann_file = sdir / "annotations.jsonl"
    ann = [
        json.loads(line)
        for line in (ann_file.read_text().splitlines() if ann_file.exists() else [])
        if line.strip()
    ]
    return meta, rows, ann


def pitch_deg(t_a_cgl: np.ndarray) -> float:
    """Elevation of the camera's view direction (OpenGL minus z) in A."""
    fwd = -t_a_cgl[:3, 2]
    return math.degrees(math.asin(float(np.clip(fwd[1], -1.0, 1.0))))


def turn_rate_deg_s(a: dict, b: dict) -> float:
    ra = np.asarray(a["T_A_Cgl"]).reshape(4, 4)[:3, :3]
    rb = np.asarray(b["T_A_Cgl"]).reshape(4, 4)[:3, :3]
    c = (np.trace(ra.T @ rb) - 1.0) / 2.0
    dt = max((b["t_ns"] - a["t_ns"]) * 1e-9, 1e-6)
    return math.degrees(math.acos(float(np.clip(c, -1.0, 1.0)))) / dt


def pick_queries(rows: list[dict], cfg: SessionFixesConfig) -> list[dict]:
    """The frames the phone would send: tracking, with an image, through the
    frame gate, at most one per period."""
    out: list[dict] = []
    last_t = None
    for i, r in enumerate(rows):
        if r.get("tracking") != "TRACKING" or not r.get("image"):
            continue
        if last_t is not None and (r["t_ns"] - last_t) * 1e-9 < cfg.period_s:
            continue
        t = np.asarray(r["T_A_Cgl"]).reshape(4, 4)
        if abs(pitch_deg(t)) > cfg.max_abs_pitch_deg:
            continue
        if i > 0 and turn_rate_deg_s(rows[i - 1], r) > cfg.max_angular_speed_deg_s:
            continue
        out.append(r)
        last_t = r["t_ns"]
    return out


def height_floors(
    ys: np.ndarray, y0: float, start_floor: int, storey_m: float
) -> np.ndarray:
    """Floor from the ARCore height: the start floor plus whole storeys."""
    return start_floor + np.round((ys - y0) / storey_m).astype(int)


def tracking_segments(frames: list[dict]) -> dict[int, int]:
    """Per frame time, how many tracking losses came before it."""
    out, seg, lost = {}, 0, False
    for f in frames:
        if f.get("tracking") != "TRACKING":
            lost = True
        elif lost:
            seg, lost = seg + 1, False
        out[f["t_ns"]] = seg
    return out


def tap_floors(ann: list[dict], ts: list[int], start_floor: int) -> np.ndarray | None:
    """Floor from the operator's Set floor taps (the last one at or before
    each time), or None when the session has none. A lift ride breaks the
    ARCore height (E-10-04), so taps win where they exist."""
    taps = sorted((a["t_ns"], a["floor"]) for a in ann if a["kind"] == "FLOOR")
    if not taps:
        return None
    out = []
    for t in ts:
        f = start_floor
        for tt, ff in taps:
            if tt <= t:
                f = ff
        out.append(f)
    return np.array(out, dtype=int)


def reference_poses(
    t_a_ccv: list[np.ndarray],
    fix_m: list[np.ndarray | None],
    cfg: SessionFixesConfig,
    segments: list[int] | None = None,
) -> list[np.ndarray | None]:
    """Per query (time order): T_M_Ccv of ARCore carried into M by a heading
    and offset fitted to the other queries' fixes (``fix_m``, camera centres
    in M or None) within ``window_m`` of path and the same tracking segment
    (ARCore's world can jump when tracking resumes), or None where fewer than
    ``min_support`` fixes agree."""
    from beliefnav_map.aliasing import fit_heading

    rng = np.random.default_rng(cfg.seed)
    pa = np.array([t[:3, 3] for t in t_a_ccv])
    steps = np.r_[0.0, np.linalg.norm(np.diff(pa, axis=0), axis=1)]
    path = np.cumsum(steps)
    have = [k for k, f in enumerate(fix_m) if f is not None]
    out: list[np.ndarray | None] = []
    for k in range(len(t_a_ccv)):
        near = [
            j
            for j in have
            if j != k
            and abs(path[j] - path[k]) <= cfg.window_m
            and (segments is None or segments[j] == segments[k])
        ]
        if len(near) < cfg.min_support:
            out.append(None)
            continue
        rot, off, ok = fit_heading(
            pa[near],
            np.array([fix_m[j] for j in near]),
            cfg.ransac_tol_m,
            cfg.ransac_iterations,
            rng,
        )
        if ok.sum() < cfg.min_support:
            out.append(None)
            continue
        out.append(fr.se3(rot, off) @ t_a_ccv[k])
    return out


def stair_spans(ann: list[dict]) -> list[tuple[int, int]]:
    """(start, end) times of each flight: the first Stairs start after the
    previous flight to the next Stairs end."""
    spans, start = [], None
    for a in sorted(ann, key=lambda a: a["t_ns"]):
        if a["kind"] == "STAIRS_START" and start is None:
            start = a["t_ns"]
        elif a["kind"] == "STAIRS_END" and start is not None:
            spans.append((start, a["t_ns"]))
            start = None
    return spans


def judge(
    t_m_ccv: np.ndarray,
    floor: int,
    ref: np.ndarray | None,
    ref_floor: int | None,
    cfg: SessionFixesConfig,
) -> dict:
    """Floor verdict (None on a stair flight) and, with a reference pose, the
    error and whether the candidate is correct. Without a floor verdict the
    pose alone decides: a wrong floor is metres off in height."""
    right = None if ref_floor is None else int(floor) == int(ref_floor)
    out: dict = {"right_floor": right}
    if ref is None:
        out.update(err_m=None, err_deg=None, correct=None)
        return out
    d = float(np.linalg.norm(t_m_ccv[:3, 3] - ref[:3, 3]))
    rel = t_m_ccv[:3, :3].T @ ref[:3, :3]
    a = math.degrees(math.acos(float(np.clip((np.trace(rel) - 1) / 2, -1, 1))))
    out.update(
        err_m=d,
        err_deg=a,
        correct=bool(
            right is not False and d <= cfg.correct_m and a <= cfg.correct_deg
        ),
    )
    return out


def label(
    rows: list[dict],
    cfg: SessionFixesConfig,
    truth: dict[tuple[str, int], np.ndarray] | None = None,
) -> None:
    """Add the judgement to every hypothesis and candidate of one session's
    query rows (time order), in place. The reference is ``truth`` (keyed by
    session and t_ns) when given, else the ARCore window fit; the window fit
    is kept in ``window_ref`` either way (the prior for ``ground_truth``)."""
    t_a = [fr.cv_from_gl(np.asarray(r["T_A_Cgl"]).reshape(4, 4)) for r in rows]
    fix_m: list[np.ndarray | None] = []
    for r in rows:
        h = r["hypotheses"][0] if r["hypotheses"] else None
        ok = (
            h is not None
            and not r.get("on_stairs")
            and h["floor"] == r["floor_from_height"]
        )
        fix_m.append(np.asarray(h["T_M_Ccv"])[:3, 3] if ok else None)
    segs = [r.get("segment", 0) for r in rows]
    window = reference_poses(t_a, fix_m, cfg, segs)
    for r, w in zip(rows, window, strict=True):
        r["window_ref"] = None if w is None else w.tolist()
        ref = w if truth is None else truth.get((r["session"], r["t_ns"]))
        r["has_reference"] = ref is not None
        ref_floor = None if r.get("on_stairs") else r["floor_from_height"]
        for h in r["hypotheses"] + r["candidates"]:
            h.update(judge(np.asarray(h["T_M_Ccv"]), h["floor"], ref, ref_floor, cfg))


def summarize(rows: list[dict], prior: float | None, cfg: SessionFixesConfig) -> dict:
    """Answer, floor and calibration figures for a list of query rows."""
    n = len(rows)
    answered = [r for r in rows if r["hypotheses"]]
    top = [r["hypotheses"][0] for r in answered]
    judged = [h for h in top if h["correct"] is not None]
    cands = [
        c
        for r in rows
        for c in r["candidates"]
        if c.get("p_correct") is not None and c["correct"] is not None
    ]
    wrong_floor = [h for h in top if h["right_floor"] is False]
    confident = prior if prior is not None else 0.5

    def ece_of(hs: list[dict]) -> float | None:
        if not hs:
            return None
        return float(
            ece(
                np.array([h["p_correct"] for h in hs]),
                np.array([1.0 if h["correct"] else 0.0 for h in hs]),
                cfg.ece_bins,
            )
        )

    lat = [r["latency_ms"]["total"] for r in rows if r.get("latency_ms")]
    return {
        "queries": n,
        "answered": len(answered),
        "answered_share": len(answered) / n if n else None,
        "with_reference": sum(1 for r in rows if r["has_reference"]),
        "top_correct": sum(1 for h in judged if h["correct"]),
        "top_judged": len(judged),
        "top_correct_share": (
            sum(1 for h in judged if h["correct"]) / len(judged) if judged else None
        ),
        "wrong_floor": len(wrong_floor),
        "floor_judged": sum(1 for h in top if h["right_floor"] is not None),
        "wrong_floor_share": (
            len(wrong_floor) / sum(1 for h in top if h["right_floor"] is not None)
            if any(h["right_floor"] is not None for h in top)
            else None
        ),
        "wrong_floor_confident": sum(
            1 for h in wrong_floor if h["p_correct"] >= confident
        ),
        "mean_p_correct_top": (
            float(np.mean([h["p_correct"] for h in judged])) if judged else None
        ),
        "ece_top": ece_of(judged),
        "candidates_judged": len(cands),
        "candidate_correct_share": (
            sum(1 for c in cands if c["correct"]) / len(cands) if cands else None
        ),
        "mean_p_correct_candidates": (
            float(np.mean([c["p_correct"] for c in cands])) if cands else None
        ),
        "ece_candidates": ece_of(cands),
        "reasons": {
            k: sum(1 for r in rows if r["reason"] == k)
            for k in sorted({str(r["reason"]) for r in rows})
        },
        "server_ms_p50": float(np.percentile(lat, 50)) if lat else None,
        "server_ms_p95": float(np.percentile(lat, 95)) if lat else None,
    }


def _hyp(h) -> dict:
    return {
        "floor": int(h.floor),
        "place": h.place_node,
        "inliers": int(h.inliers),
        "T_M_Ccv": fr.from_row_major(h.T_M_Ccv).tolist(),
        "p_correct": float(h.p_correct),
        "cov6": h.cov6,
    }


def load_truth(gt_dir: Path) -> dict[tuple[str, int], np.ndarray]:
    """Reference-map truth (``ground_truth --refine`` output) by session and
    t_ns."""
    out = {}
    for line in (gt_dir / "gt.jsonl").read_text().splitlines():
        if line.strip():
            g = json.loads(line)
            out[(g["session"], int(g["t_ns"]))] = np.asarray(g["T_M_Ccv"]).reshape(4, 4)
    return out


def prior_rows(rows: list[dict], sdir: Path) -> list[dict]:
    """Rows for ``ground_truth --refine``: the full-resolution image, ARCore
    pose and the window fit as the prior."""
    return [
        {
            "id": f"{r['session']}/{r['t_ns']}",
            "session": r["session"],
            "t_ns": r["t_ns"],
            "image": str(sdir / "images" / r["image"]),
            "intrinsics": r["intrinsics"],
            "T_A_Cgl": r["T_A_Cgl"],
            "T_M_Ccv": np.asarray(r["window_ref"]).reshape(16).tolist(),
            "floor": r["floor_from_height"],
        }
        for r in rows
        if r["window_ref"] is not None
    ]


def run(
    map_dir: Path,
    sessions: list[Path],
    out: Path,
    cfg: SessionFixesConfig,
    truth_dir: Path | None = None,
    exp_id: str | None = None,
) -> dict:
    from beliefnav_api.localize.index import MapIndex
    from beliefnav_api.localize.models import GpuModels
    from beliefnav_api.localize.pipeline import (
        Localizer,
        PCorrect,
        calibrator_dir,
        cov_inflation,
    )
    from beliefnav_core.config import LocalizationConfig
    from beliefnav_eval.localize_eval import query

    lcfg = LocalizationConfig()
    ix = MapIndex.load(map_dir, lcfg)
    cal = calibrator_dir(ix.map_version)
    pc = PCorrect(lcfg, cal / "p_correct.json")
    loc = Localizer(
        ix, GpuModels(), lcfg, pc, cov_inflation(cal / "cov_inflation.json")
    )
    loc.models.warm_up()
    floors = sorted(ix.floor_y)
    storey = float(np.median(np.diff([ix.floor_y[f] for f in floors])))
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "map": str(map_dir),
        "map_version": ix.map_version,
        "config": cfg.model_dump(),
        "storey_m": storey,
        "truth": str(truth_dir) if truth_dir else "ARCore window fit",
        "sessions": {},
    }
    truth = load_truth(truth_dir) if truth_dir else None
    priors: list[dict] = []
    prior = None
    all_rows: list[dict] = []
    with (out / "fixes.jsonl").open("w") as fd:
        for sdir in sessions:
            meta, frames, ann = load_session(sdir)
            picked = pick_queries(frames, cfg)
            y0 = float(np.asarray(frames[0]["T_A_Cgl"]).reshape(4, 4)[1, 3])
            ys = np.array(
                [np.asarray(r["T_A_Cgl"]).reshape(4, 4)[1, 3] for r in picked]
            )
            hf = height_floors(ys, y0, meta["start_floor"], storey)
            tapped = tap_floors(ann, [r["t_ns"] for r in picked], meta["start_floor"])
            if tapped is not None:
                hf = tapped
            spans = stair_spans(ann)
            segment_of = tracking_segments(frames)
            rows = []
            for r, f in zip(picked, hf, strict=True):
                k = r["image_intrinsics"]
                q = {
                    "image": sdir / "images" / r["image"],
                    "intrinsics": [k["fx"], k["fy"], k["cx"], k["cy"], k["w"], k["h"]],
                    "T_A_Cgl": r["T_A_Cgl"],
                    "t_ns": r["t_ns"],
                }
                jpeg, m = query(q, cfg.query_width_px, cfg.jpeg_quality)
                m = m.model_copy(update={"map_version": ix.map_version})
                resp, debug = loc.localize(jpeg, m)
                if resp.calibrator is not None:
                    prior = resp.calibrator.prior_correct
                rows.append(
                    {
                        "session": meta["session_id"],
                        "t_ns": r["t_ns"],
                        "t_s": (r["t_ns"] - frames[0]["t_ns"]) * 1e-9,
                        "image": r["image"],
                        "T_A_Cgl": r["T_A_Cgl"],
                        "intrinsics": q["intrinsics"],
                        "floor_from_height": int(f),
                        "on_stairs": any(a <= r["t_ns"] <= b for a, b in spans),
                        "segment": segment_of[r["t_ns"]],
                        "reason": None if resp.reason is None else resp.reason.value,
                        "latency_ms": resp.latency_ms.model_dump(),
                        "hypotheses": [_hyp(h) for h in resp.hypotheses],
                        "response": resp.model_dump(mode="json"),
                        "candidates": [
                            {
                                **{k: v for k, v in d.items() if k != "cov6"},
                                "T_M_Ccv": np.asarray(d["T_M_Ccv"]).tolist(),
                            }
                            for d in debug
                        ],
                    }
                )
            label(rows, cfg, truth)
            priors += prior_rows(rows, sdir)
            for r in rows:
                fd.write(json.dumps(r, default=str) + "\n")
            all_rows += rows
            report["sessions"][meta["session_id"]] = {
                "kind": meta["kind"],
                "start_floor": meta["start_floor"],
                "duration_s": (frames[-1]["t_ns"] - frames[0]["t_ns"]) * 1e-9,
                "annotations": [
                    {
                        "t_s": (a["t_ns"] - frames[0]["t_ns"]) * 1e-9,
                        "kind": a["kind"],
                        **({"note": a["note"]} if a.get("note") else {}),
                    }
                    for a in ann
                ],
                **summarize(rows, prior, cfg),
            }
    (out / "prior").mkdir(exist_ok=True)
    (out / "prior" / "gt.jsonl").write_text(
        "".join(json.dumps(g) + "\n" for g in priors)
    )
    report["prior_correct"] = prior
    report["all"] = summarize(all_rows, prior, cfg)
    report["generated_at_s"] = time.time()
    (out / "report.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    (out / "report.md").write_text(markdown(report))
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                exp_id,
                {"session_fixes": cfg, "localization": lcfg},
                extra={
                    "map_version": ix.map_version,
                    "calibrator": None if pc.info() is None else pc.info().model_dump(),
                    "sessions": [str(x) for x in sessions],
                    "truth": report["truth"],
                },
            ),
            out,
        )
    return report


def _f(v, fmt="{:.3f}") -> str:
    return "n/a" if v is None else fmt.format(v)


def markdown(rep: dict) -> str:
    lines = [
        f"# Server fixes on sessions, map {rep['map_version']}",
        "",
        f"One query per {rep['config']['period_s']} s through the phone's frame gate; "
        f"reference: {rep['truth']} (ARCore window {rep['config']['window_m']} m), "
        "correct within "
        f"{rep['config']['correct_m']} m and {rep['config']['correct_deg']} deg on the "
        f"floor from the ARCore height (storey {rep['storey_m']:.2f} m; no floor "
        "verdict on a stair flight). "
        "Confident means p_correct at or above the base rate "
        f"{_f(rep['prior_correct'])}.",
        "",
        "| Session | Kind | Queries | Answered | Top correct | Wrong floor "
        "(confident) | Mean p top | ECE top | ECE cand. | Server p50 ms |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for sid, s in [*rep["sessions"].items(), ("all", rep["all"])]:
        lines.append(
            f"| {sid} | {s.get('kind', '')} | {s['queries']} | "
            f"{s['answered']} ({_f(s['answered_share'], '{:.0%}')}) | "
            f"{s['top_correct']} of {s['top_judged']} "
            f"({_f(s['top_correct_share'], '{:.0%}')}) | "
            f"{s['wrong_floor']} ({s['wrong_floor_confident']}) | "
            f"{_f(s['mean_p_correct_top'])} | {_f(s['ece_top'])} | "
            f"{_f(s['ece_candidates'])} | {_f(s['server_ms_p50'], '{:.0f}')} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--map", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--truth",
        type=Path,
        default=None,
        help="reference-map truth from ground_truth --refine on OUT/prior",
    )
    ap.add_argument("--exp-id", default=None, help="writes run.json (E-<step>-<nn>)")
    ap.add_argument("sessions", type=Path, nargs="+")
    a = ap.parse_args(argv)
    rep = run(a.map, a.sessions, a.out, SessionFixesConfig(), a.truth, a.exp_id)
    print(markdown(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
