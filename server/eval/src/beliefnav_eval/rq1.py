"""RQ1, pipeline accuracy (docs/09 §3.2, S13.4): the four systems on the
held-out floor 5 queries of E-09-01 (reference truth), each on a map built
the same way (``model_bench.feature_map``: its local features triangulated at
the published map's poses), plus our pipeline as deployed on the published
map.

- B-classic: NetVLAD retrieval, SuperPoint + LightGlue, the top
  ``classic_top_k`` images' matches pooled into one PnP, one pose.
- B-hloc: the same with SALAD retrieval (hloc's current practice).
- Ours-SH: MegaLoc, ALIKED + LightGlue, place clusters and gravity-checked
  PnP (the server's ``Localizer``), its top hypothesis.
- Ours-MH: the same returning calibrated hypotheses, scored as top-1 and as
  oracle top-k.

The baselines have no gravity check and no place clustering: that is what
separates them from ours, with the map, the queries and the truth equal.

Run from ``server/`` (GPU; services may stay up):
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.rq1 --out DIR
"""

from __future__ import annotations

import argparse
import io
import json
import os
import time
from pathlib import Path

import numpy as np

from beliefnav_core.config import Config, LocalizationConfig


class Rq1Config(Config):
    map_dir: str = "maps/bmsce_pj/bmsce_pj_v3-ccfe7001"
    gt_dir: str = "experiments/s9_gt_ref"
    floor: int = 5
    spacing_m: float = 2.0  # as E-09-02
    width_px: int = 640
    jpeg_quality: int = 90
    # hloc retrieves 20 to 50 images per query; 20 is its indoor setting.
    classic_top_k: int = 20
    netvlad: str = "models/netvlad/Pitts30K_struct.mat"


def data_root() -> Path:
    return Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()


class Retrieval:
    """A global descriptor on upright images: MegaLoc as the server runs
    it, SALAD through ``model_bench``, or NetVLAD."""

    def __init__(self, name: str, models, cfg: Rq1Config, device: str = "cuda"):
        self.name = name
        if name == "megaloc":
            self.fn = models.describe
            return
        if name == "netvlad":
            from beliefnav_eval.netvlad import NetVLADDescriber

            nv = NetVLADDescriber(data_root() / cfg.netvlad, device)
            self.fn = lambda im, k: nv(im.rotate(90 * k, expand=True))
            return
        import torch

        from beliefnav_eval.model_bench import load_global

        model, tf = load_global(name, device)

        def fn(im, k):
            x = tf(im.convert("RGB").rotate(90 * k, expand=True))[None].to(device)
            with torch.inference_mode():
                d = model(x)
                d = d[0] if isinstance(d, tuple) else d
            return torch.nn.functional.normalize(d.float(), dim=-1)[0].cpu().numpy()

        self.fn = fn

    def __call__(self, image, turns: int) -> np.ndarray:
        return np.asarray(self.fn(image, turns), dtype=np.float32)


def keyframe_descriptors(ix, kf_turns, retrieval: Retrieval) -> np.ndarray:
    from PIL import Image

    rows = []
    for name, k in zip(ix.names, kf_turns, strict=True):
        with Image.open(data_root() / name) as im:
            rows.append(retrieval(im.convert("RGB"), k))
    d = np.stack(rows)
    return d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12)


def classic_localize(ix, models, desc, retrieval, jpeg, meta, cfg, loc_cfg):
    """The baselines: top-k retrieval, every match pooled, one RANSAC PnP."""
    import pycolmap
    from PIL import Image

    from beliefnav_api.localize.pipeline import _upright_turns
    from beliefnav_core import frames as fr

    t0 = time.perf_counter()
    image = Image.open(io.BytesIO(jpeg)).convert("RGB")
    k = meta.intrinsics
    sx, sy = image.width / k.w, image.height / k.h
    intr = (k.fx * sx, k.fy * sy, k.cx * sx, k.cy * sy)
    turns = _upright_turns(meta.T_A_Cgl)
    top = np.argsort(-(desc @ retrieval(image, turns)))[: cfg.classic_top_k]
    t1 = time.perf_counter()
    q = models.local(np.asarray(image), turns)
    matches = models.match(q, [ix.local(int(j)) for j in top])
    t2 = time.perf_counter()
    p2, p3, seen = [], [], set()
    for j, m in zip(top, matches, strict=True):
        pid = ix.point_ids[int(j)]
        for qi, ki in m:
            if qi in seen or ki >= len(pid) or pid[ki] < 0:
                continue
            seen.add(int(qi))
            p2.append(q["keypoints"][qi])
            p3.append(ix.xyz[int(pid[ki])])
    pose = None
    if len(p2) >= loc_cfg.min_inliers:
        cam = pycolmap.Camera(
            model="PINHOLE",
            width=image.width,
            height=image.height,
            params=list(intr),
        )
        est = pycolmap.AbsolutePoseEstimationOptions()
        est.ransac.max_error = loc_cfg.reprojection_px_at_640 * image.width / 640.0
        est.ransac.max_num_trials = loc_cfg.ransac_max_iterations
        ret = pycolmap.estimate_and_refine_absolute_pose(
            np.asarray(p2, float), np.asarray(p3, float), cam, est
        )
        if ret is not None and int(ret["num_inliers"]) >= loc_cfg.min_inliers:
            cfw = ret["cam_from_world"].matrix()
            t_m = fr.se3_inverse(np.vstack([cfw, [0, 0, 0, 1]]))
            floor = ix.floor_of(float(t_m[1, 3]), int(ix.floors[int(top[0])]))
            pose = (t_m, floor, int(ret["num_inliers"]))
    t3 = time.perf_counter()
    ms = lambda a, b: (b - a) * 1000.0  # noqa: E731
    lat = {
        "retrieval": ms(t0, t1),
        "matching": ms(t1, t2),
        "pnp": ms(t2, t3),
        "total": ms(t0, t3),
    }
    return pose, lat


def queries(cfg: Rq1Config):
    from beliefnav_eval.localize_eval import query, spaced

    gt_dir = data_root() / cfg.gt_dir
    rows = [json.loads(x) for x in (gt_dir / "gt.jsonl").read_text().splitlines() if x]
    qs = spaced(rows, cfg.spacing_m)
    return qs, [query(r, cfg.width_px, cfg.jpeg_quality) for r in qs]


def run_baseline(name, global_name, built, cfg, qs, qjpeg) -> dict:
    from beliefnav_eval.localize_eval import evaluate, judge

    ix, models, kf_turns, info = built
    retrieval = Retrieval(global_name, models.m, cfg)
    desc = keyframe_descriptors(ix, kf_turns, retrieval)
    loc_cfg = LocalizationConfig()
    sig = {r["id"]: r["sigma_m"] for r in qs}
    results = []
    for r, (jpeg, meta) in zip(qs, qjpeg, strict=True):
        pose, lat = classic_localize(
            ix, models, desc, retrieval, jpeg, meta, cfg, loc_cfg
        )
        top = None
        if pose is not None:
            # No covariance and no p_correct: a single pose, as the baseline.
            top = judge(pose[0], pose[1], r, sig, None, 0.5)
        results.append(
            {
                "query": r["id"],
                "latency": lat,
                "top": top,
                "returned": [top] if top else [],
            }
        )
    # The first query pays the CUDA warm-up, as in E-09.
    m = evaluate(results[1:])
    # A single uncalibrated pose: no p_correct and no covariance to judge.
    for k in ("p_correct_ece", "p_correct_mean", "nees_pos", "nees4"):
        m.pop(k, None)
    m.update({"system": name, "retrieval": global_name, "local": "superpoint", **info})
    return m


def run_ours(cfg, qs, qjpeg) -> dict:
    from beliefnav_api.localize.pipeline import Localizer
    from beliefnav_eval.localize_eval import evaluate, judge
    from beliefnav_eval.model_bench import feature_map

    ix, models, _, info = feature_map("aliked", data_root() / cfg.map_dir, cfg.floor)
    loc = Localizer(ix, models, LocalizationConfig())
    sig = {r["id"]: r["sigma_m"] for r in qs}
    results = []
    for r, (jpeg, meta) in zip(qs, qjpeg, strict=True):
        resp, _ = loc.localize(
            jpeg, meta.model_copy(update={"map_version": ix.map_version})
        )
        ret = [
            judge(
                np.asarray(h.T_M_Ccv).reshape(4, 4),
                h.floor,
                r,
                sig,
                h.cov6,
                h.p_correct,
            )
            for h in resp.hypotheses
        ]
        results.append(
            {
                "query": r["id"],
                "latency": resp.latency_ms.model_dump(),
                "top": ret[0] if ret else None,
                "returned": ret,
                "k": len(ret),
            }
        )
    m = evaluate(results[1:])
    m["mean_hypotheses"] = float(np.mean([r["k"] for r in results[1:]]))
    m.update({"system": "Ours", "retrieval": "megaloc", "local": "aliked", **info})
    return m


def run_deployed(out: Path, cfg: Rq1Config) -> dict:
    """Ours as served: the published map (its own reconstruction, denser than
    the equally built ones), through ``localize_eval``."""
    from beliefnav_eval.localize_eval import run as localize_eval

    rep = localize_eval(
        data_root() / cfg.map_dir,
        data_root() / cfg.gt_dir,
        out,
        ["default"],
        cfg.spacing_m,
        cfg.width_px,
        cfg.jpeg_quality,
        None,
    )
    m = rep["variants"]["default"]
    m.update(
        {"system": "Ours (published map)", "retrieval": "megaloc", "local": "aliked"}
    )
    return m


def run(out: Path, cfg: Rq1Config, exp_id: str | None = None) -> dict:
    from beliefnav_eval.model_bench import feature_map

    qs, qjpeg = queries(cfg)
    sp = feature_map("superpoint", data_root() / cfg.map_dir, cfg.floor)
    rows = {
        "B-classic": run_baseline("B-classic", "netvlad", sp, cfg, qs, qjpeg),
        "B-hloc": run_baseline("B-hloc", "salad", sp, cfg, qs, qjpeg),
    }
    del sp
    ours = run_ours(cfg, qs, qjpeg)
    rows["Ours-SH"] = {**ours, "system": "Ours-SH"}
    rows["Ours-MH"] = {**ours, "system": "Ours-MH"}
    rows["Ours (published map)"] = run_deployed(out / "deployed", cfg)
    doc = {"config": cfg.model_dump(), "queries": len(qs) - 1, "systems": rows}
    out.mkdir(parents=True, exist_ok=True)
    (out / "rq1.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(exp_id, {"rq1": cfg, "localization": LocalizationConfig()}),
            out,
        )
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    a = ap.parse_args(argv)
    doc = run(a.out, Rq1Config(), a.exp_id)
    for k, v in doc["systems"].items():
        print(
            k,
            {x: v.get(x) for x in ("recall_0.25m_2deg", "recall_1.0m_10deg")},
            v.get("oracle_recall_1m"),
            v.get("wrong_floor_rate"),
            v["latency_ms"]["p50"],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
