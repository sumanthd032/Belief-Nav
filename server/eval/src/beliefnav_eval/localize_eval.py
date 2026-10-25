"""Localization evaluation harness (S9.3, docs/10 P3.3, docs/09 §3.1): one
command, one report.

Held-out queries with pseudo ground truth (``beliefnav_eval.ground_truth``)
are sent through the server pipeline at the routine query size, for one or
more pipeline variants. The report gives recall at (0.25 m, 2 deg),
(0.5 m, 5 deg) and (1 m, 10 deg) with the correct floor, the oracle recall
over all returned hypotheses, the wrong-floor and wrong-place rates, the
empty rate, server latency (p50, p95, per stage), NEES of the position
covariance and the calibration error of ``p_correct``. Every candidate with
its features and labels goes to ``candidates.jsonl`` for the calibrators
(S9.5). The floor height check of D-0142 is part of the report.

Run from ``server/`` with the GPU environment:
    uv run --group gpu python -m beliefnav_eval.localize_eval \\
        --map MAP_VERSION_DIR --gt GT_DIR --out DIR [--variants default,...]
"""

from __future__ import annotations

import argparse
import io
import json
import math
import time
import uuid
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.calibration.metrics import ece
from beliefnav_core.config import LocalizationConfig
from beliefnav_core.schemas import api

THRESHOLDS = ((0.25, 2.0), (0.5, 5.0), (1.0, 10.0))
WRONG_PLACE_M = 2.0
# A candidate counts as correct for the calibrators at the loosest threshold
# on the right floor (docs/07 §3.2).
CORRECT = THRESHOLDS[-1]

VARIANTS: dict[str, dict] = {
    "default": {},
    "no_stray_filter": {"filter_stray_points": False},
    "two_per_cluster": {"keyframes_per_cluster": 2},
    "one_per_cluster": {"keyframes_per_cluster": 1},
    "four_clusters_two": {"max_clusters": 4, "keyframes_per_cluster": 2},
    "fallback_snap": {"fallback_enabled": True, "fallback_method": "snap"},
    "fallback_depth": {"fallback_enabled": True, "fallback_method": "depth"},
}


def pose_error(t_est: np.ndarray, t_gt: np.ndarray) -> tuple[float, float]:
    d = float(np.linalg.norm(t_est[:3, 3] - t_gt[:3, 3]))
    rel = t_est[:3, :3].T @ t_gt[:3, :3]
    a = math.degrees(math.acos(float(np.clip((np.trace(rel) - 1) / 2, -1, 1))))
    return d, a


def spaced(rows: list[dict], spacing_m: float) -> list[dict]:
    """One query per ``spacing_m`` walked, per session."""
    out: list[dict] = []
    last: dict[str, np.ndarray] = {}
    for r in rows:
        c = np.asarray(r["T_M_Ccv"]).reshape(4, 4)[:3, 3]
        p = last.get(r["session"])
        if p is None or np.linalg.norm(c - p) >= spacing_m:
            out.append(r)
            last[r["session"]] = c
    return out


def query(r: dict, width: int, quality: int) -> tuple[bytes, api.LocalizeMeta]:
    from PIL import Image

    fx, fy, cx, cy, w, h = r["intrinsics"]
    s = width / w
    with Image.open(r["image"]) as im:
        small = im.convert("RGB").resize((width, round(h * s)), Image.BOX)
    buf = io.BytesIO()
    small.save(buf, "JPEG", quality=quality)
    t_a = np.asarray(r["T_A_Cgl"]).reshape(4, 4)
    meta = api.LocalizeMeta(
        map_version="eval",
        device_id="eval",
        request_id=uuid.uuid4(),
        priority=api.Priority.NORMAL,
        t_ns=r["t_ns"],
        intrinsics=api.Intrinsics(
            fx=fx * s, fy=fy * s, cx=cx * s, cy=cy * s, w=width, h=round(h * s)
        ),
        T_A_Cgl=fr.to_row_major(t_a),
        gravity_Cgl=[float(v) for v in fr.gravity_in_camera(t_a)],
    )
    return buf.getvalue(), meta


def floor_height_check(map_dir: Path) -> dict:
    """Floor level from the camera height (frame.json) against the floor
    surface seen in the 3D points: the densest 2 cm layer within 0.6 m
    below the level."""
    import pycolmap

    rec = pycolmap.Reconstruction(str(map_dir / "sfm"))
    frame = json.loads((map_dir / "frame.json").read_text())
    y = np.array([p.xyz[1] for p in rec.points3D.values()])
    out = {}
    for f, level in frame["floor_y_m"].items():
        near = y[(y > level - 0.6) & (y < level + 0.3)]
        if len(near) < 100:
            continue
        hist, edges = np.histogram(near, bins=np.arange(level - 0.6, level + 0.3, 0.02))
        surface = float(edges[np.argmax(hist)] + 0.01)
        out[f] = {"level_m": level, "surface_m": surface, "offset_m": level - surface}
    return out


def evaluate(results: list[dict]) -> dict:
    n = len(results)
    top = [r["top"] for r in results]
    out: dict = {"queries": n}
    for d, a in THRESHOLDS:
        ok = [
            t is not None and t["right_floor"] and t["err_m"] <= d and t["err_deg"] <= a
            for t in top
        ]
        out[f"recall_{d}m_{a:g}deg"] = float(np.mean(ok)) if n else 0.0
    d, a = CORRECT
    out["oracle_recall_1m"] = (
        float(
            np.mean(
                [
                    any(
                        c["right_floor"] and c["err_m"] <= d and c["err_deg"] <= a
                        for c in r["returned"]
                    )
                    for r in results
                ]
            )
        )
        if n
        else 0.0
    )
    answered = [t for t in top if t is not None]
    out["answered"] = len(answered) / n if n else 0.0
    out["fallback_used"] = sum(1 for r in results if r.get("fallback"))
    out["wrong_floor_rate"] = (
        float(np.mean([not t["right_floor"] for t in answered])) if answered else 0.0
    )
    out["wrong_place_rate"] = (
        float(
            np.mean([t["right_floor"] and t["err_m"] > WRONG_PLACE_M for t in answered])
        )
        if answered
        else 0.0
    )
    lat = np.array([r["latency"]["total"] for r in results])
    out["latency_ms"] = {
        "p50": float(np.median(lat)),
        "p95": float(np.percentile(lat, 95)),
        **{
            k: float(np.median([r["latency"][k] for r in results]))
            for k in ("retrieval", "matching", "pnp")
        },
    }
    # NEES of the top position on correct answers, with the truth's own
    # uncertainty added to the covariance.
    nees = [
        t["nees_pos"]
        for t in answered
        if t["right_floor"] and t["err_m"] <= d and "nees_pos" in t
    ]
    out["nees_pos"] = (
        {"median": float(np.median(nees)), "mean": float(np.mean(nees)), "n": len(nees)}
        if nees
        else None
    )
    n4 = [
        t["nees4"]
        for t in answered
        if t["right_floor"] and t["err_m"] <= d and "nees4" in t
    ]
    out["nees4"] = (
        {"median": float(np.median(n4)), "mean": float(np.mean(n4)), "n": len(n4)}
        if n4
        else None
    )
    if answered:
        p = np.array([t["p_correct"] for t in answered])
        y = np.array(
            [
                t["right_floor"] and t["err_m"] <= d and t["err_deg"] <= a
                for t in answered
            ]
        )
        out["p_correct_ece"] = float(ece(p, y))
        out["p_correct_mean"] = float(p.mean())
        out["top_correct_rate"] = float(y.mean())
    return out


def run(
    map_dir: Path,
    gt_dir: Path,
    out: Path,
    variants: list[str],
    spacing_m: float,
    width: int,
    quality: int,
    limit: int | None,
) -> dict:
    from beliefnav_api.localize.index import MapIndex
    from beliefnav_api.localize.models import GpuModels
    from beliefnav_api.localize.pipeline import (
        Localizer,
        PCorrect,
        calibrator_dir,
        cov_inflation,
    )

    rows = [
        json.loads(line)
        for line in (gt_dir / "gt.jsonl").read_text().splitlines()
        if line.strip()
    ]
    qs = spaced(rows, spacing_m)[: limit or None]
    out.mkdir(parents=True, exist_ok=True)
    models = GpuModels()
    models.warm_up()
    queries = [query(r, width, quality) for r in qs]
    gt_sigma = {r["id"]: r["sigma_m"] for r in qs}
    report: dict = {
        "map": str(map_dir),
        "gt": str(gt_dir),
        "spacing_m": spacing_m,
        "query_width_px": width,
        "thresholds": THRESHOLDS,
        "floor_height": floor_height_check(map_dir),
        "variants": {},
    }
    indexes: dict[bool, MapIndex] = {}
    cand_file = (out / "candidates.jsonl").open("w")
    for name in variants:
        cfg = replace_cfg(LocalizationConfig(), VARIANTS[name])
        if cfg.filter_stray_points not in indexes:
            indexes[cfg.filter_stray_points] = MapIndex.load(map_dir, cfg)
        ix = indexes[cfg.filter_stray_points]
        cal = calibrator_dir(ix.map_version)
        loc = Localizer(
            ix,
            models,
            cfg,
            PCorrect(cfg, cal / "p_correct.json"),
            cov_inflation(cal / "cov_inflation.json"),
        )
        if cfg.fallback_enabled:
            from beliefnav_api.localize.fallback import DenseFallback, Roma

            if "roma" not in indexes:
                indexes["roma"] = Roma()
            loc.fallback = DenseFallback(
                map_dir,
                indexes["roma"],
                cal.parent / "depth",
                Path.home() / "bn-data",
            )
        results = []
        t0 = time.time()
        for r, (jpeg, meta) in zip(qs, queries, strict=True):
            m = meta.model_copy(update={"map_version": ix.map_version})
            resp, debug = loc.localize(jpeg, m)

            returned = [
                judge(
                    fr.from_row_major(h.T_M_Ccv),
                    h.floor,
                    r,
                    gt_sigma,
                    h.cov6,
                    h.p_correct,
                )
                for h in resp.hypotheses
            ]
            for dbg in debug:
                j = judge(
                    np.asarray(dbg["T_M_Ccv"]),
                    dbg["floor"],
                    r,
                    gt_sigma,
                    dbg["cov6"],
                    dbg.get("p_correct"),
                )
                d, a = CORRECT
                cand_file.write(
                    json.dumps(
                        {
                            "variant": name,
                            "query": r["id"],
                            **{
                                k: v
                                for k, v in dbg.items()
                                if k not in ("T_M_Ccv", "cov6")
                            },
                            **j,
                            "correct": bool(
                                j["right_floor"]
                                and j["err_m"] <= d
                                and j["err_deg"] <= a
                            ),
                        }
                    )
                    + "\n"
                )
            results.append(
                {
                    "query": r["id"],
                    "session": r["session"],
                    "latency": resp.latency_ms.model_dump(),
                    "reason": resp.reason,
                    "top": returned[0] if returned else None,
                    "returned": returned,
                    "fallback": any(d.get("fallback") for d in debug),
                }
            )
        m = evaluate(
            results[1:] if len(results) > 1 else results
        )  # the first pays for cold caches
        m["seconds"] = time.time() - t0
        report["variants"][name] = m
        (out / f"results_{name}.json").write_text(
            json.dumps(results, indent=1, default=str)
        )
        print(
            name,
            json.dumps({k: v for k, v in m.items() if k != "latency_ms"}),
            m["latency_ms"],
        )
    cand_file.close()
    (out / "report.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    (out / "report.md").write_text(markdown(report))
    return report


def judge(
    t_m: np.ndarray,
    floor: int,
    truth: dict,
    gt_sigma: dict,
    cov=None,
    p: float | None = None,
) -> dict:
    """Error of one hypothesis against the truth row, and its position NEES
    with the truth's own uncertainty added."""
    t_gt = np.asarray(truth["T_M_Ccv"]).reshape(4, 4)
    e_m, e_deg = pose_error(t_m, t_gt)
    j = {
        "floor": floor,
        "right_floor": floor == truth["floor"],
        "err_m": e_m,
        "err_deg": e_deg,
        "p_correct": p,
    }
    if cov is not None:
        c6 = np.asarray(cov).reshape(6, 6)
        g2 = gt_sigma[truth["id"]] ** 2
        dv = t_m[:3, 3] - t_gt[:3, 3]
        j["nees_pos"] = float(dv @ np.linalg.solve(c6[:3, :3] + np.eye(3) * g2, dv))
        # Position and heading, the four the phone's filter uses (docs/07
        # §2.2); the heading error is the turn about M's +y axis.
        e4 = np.array([*dv, yaw_error_rad(t_m, t_gt)])
        c4 = c6[np.ix_(YAW4, YAW4)]
        g4 = [g2, g2, g2, math.radians(truth.get("sigma_rot_deg", 0.0)) ** 2]
        j["nees4"] = float(e4 @ np.linalg.solve(c4 + np.diag(g4), e4))
        j["e4"] = e4.tolist()
        j["cov4"] = c4.tolist()
        j["gt4"] = g4
    return j


YAW4 = [0, 1, 2, 4]  # x, y, z and the rotation about +y in cov6


def yaw_error_rad(t_est: np.ndarray, t_gt: np.ndarray) -> float:
    """Turn about M's +y axis taking the true camera to the estimate."""
    r = t_est[:3, :3] @ t_gt[:3, :3].T
    return math.atan2(r[0, 2] - r[2, 0], r[0, 0] + r[2, 2])


def replace_cfg(cfg: LocalizationConfig, changes: dict) -> LocalizationConfig:
    return LocalizationConfig.model_validate({**cfg.model_dump(), **changes})


def markdown(rep: dict) -> str:
    cols = [f"recall_{d}m_{a:g}deg" for d, a in THRESHOLDS]
    head = ["Variant", "Queries"]
    head += [c.replace("recall_", "R ").replace("_", " ") for c in cols]
    head += ["Oracle 1 m", "Wrong floor", "Wrong place", "Answered"]
    head += ["p50 ms", "p95 ms", "NEES med", "ECE"]
    lines = [
        "# Localization report",
        "",
        f"Map `{rep['map']}`, truth `{rep['gt']}`, one query per "
        f"{rep['spacing_m']} m, {rep['query_width_px']} px wide.",
        "",
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
    ]
    for name, m in rep["variants"].items():
        nees = m["nees_pos"]["median"] if m.get("nees_pos") else float("nan")
        cells = [name, str(m["queries"])] + [f"{m[c]:.3f}" for c in cols]
        cells += [
            f"{m[k]:.3f}"
            for k in (
                "oracle_recall_1m",
                "wrong_floor_rate",
                "wrong_place_rate",
                "answered",
            )
        ]
        cells += [
            f"{m['latency_ms']['p50']:.0f}",
            f"{m['latency_ms']['p95']:.0f}",
            f"{nees:.2f}",
            f"{m.get('p_correct_ece', float('nan')):.3f}",
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "Floor height check (D-0142):", ""]
    for f, v in rep["floor_height"].items():
        lines.append(
            f"- floor {f}: level {v['level_m']:.2f} m, floor surface in the points "
            f"{v['surface_m']:.2f} m, offset {v['offset_m']:+.2f} m"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--map", type=Path, required=True)
    ap.add_argument("--gt", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--variants", default="default")
    ap.add_argument("--spacing", type=float, default=2.0)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--quality", type=int, default=90)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args(argv)
    run(
        a.map,
        a.gt,
        a.out,
        a.variants.split(","),
        a.spacing,
        a.width,
        a.quality,
        a.limit,
    )
    print((a.out / "report.md").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
