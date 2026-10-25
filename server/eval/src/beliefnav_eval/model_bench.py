"""Model benchmark (S9.4, docs/10 P3.4): MegaLoc against SALAD and BoQ for
retrieval, ALIKED against SuperPoint for local features, on our held-out
queries (S2) and on the public LaMAR CAB subset (D-0145).

Retrieval: recall at 1, 5 and 10, a hit being a database image whose
camera lies within ``HIT_M`` and ``HIT_DEG`` of the query's true camera;
on a multi-floor map also the rate of a rank-1 image on the wrong floor;
the time per image.

Local features (S2 only): each feature's map of floor 5 is triangulated at
the published map's fixed poses (``triangulate_tracks``) and the held-out
queries go through the server's own Localizer, so only the feature differs.

Run from ``server/`` with the GPU environment:
    uv run --group gpu python -m beliefnav_eval.model_bench s2 \\
        --map MAP --gt GT --out DIR
    uv run --group gpu python -m beliefnav_eval.model_bench lamar --run RUN --out DIR
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import types
from pathlib import Path

import numpy as np

from beliefnav_core.config import FeatureConfig

HIT_M = 3.0
HIT_DEG = 30.0
KS = (1, 5, 10)
SALAD = ("serizba/salad:6aede13a3f6c25750bf7fde10209c06cb73060bb", "dinov2_salad", {})
BOQ = (
    "amaralibey/Bag-of-Queries:1a4965ea7dfd9bd0dd846adf7a0e430f68101d12",
    "get_trained_boq",
    {"backbone_name": "dinov2", "output_dim": 12288},
)
GLOBAL_SIZE = 322
LOCAL = {
    "aliked": ("aliked-n16", "aliked+lightglue"),
    "superpoint": ("superpoint_aachen", "superpoint+lightglue"),
}


def _stub_training_imports() -> None:
    """SALAD's model file imports its training framework and losses; at
    inference neither is used, so light stand-ins are enough."""
    import torch

    class _Any:
        def __getattr__(self, n):
            return _Any()

        def __call__(self, *a, **k):
            return _Any()

    if "pytorch_lightning" not in sys.modules:
        pl = types.ModuleType("pytorch_lightning")

        class LightningModule(torch.nn.Module):
            def save_hyperparameters(self, *a, **k):
                pass

        pl.LightningModule = LightningModule
        sys.modules["pytorch_lightning"] = pl
    if "pytorch_metric_learning" not in sys.modules:
        pml = types.ModuleType("pytorch_metric_learning")
        for sub in ("losses", "miners", "distances"):
            setattr(pml, sub, _Any())
            sys.modules[f"pytorch_metric_learning.{sub}"] = getattr(pml, sub)
        sys.modules["pytorch_metric_learning"] = pml


def load_global(name: str, device: str):
    """(model, transform) of a retrieval model; descriptors are unit rows."""
    import torch
    import torchvision.transforms as tv

    from beliefnav_map import features

    if name == "megaloc":
        return features.load_global_model(FeatureConfig(), device)
    _stub_training_imports()
    repo, fn, kw = SALAD if name == "salad" else BOQ
    model = torch.hub.load(repo, fn, trust_repo=True, **kw).eval().to(device)
    tf = tv.Compose(
        [
            tv.Resize((GLOBAL_SIZE, GLOBAL_SIZE)),
            tv.ToTensor(),
            tv.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )
    return model, tf


def describe(
    model, tf, paths: list[str], device: str, batch: int = 16
) -> tuple[np.ndarray, float]:
    """Descriptors of image files and the GPU time per image (ms)."""
    import torch
    from PIL import Image

    rows, spent = [], 0.0
    with torch.inference_mode():
        for i in range(0, len(paths), batch):
            ims = []
            for p in paths[i : i + batch]:
                with Image.open(p) as im:
                    ims.append(tf(im.convert("RGB")))
            x = torch.stack(ims).to(device)
            if device == "cuda":
                torch.cuda.synchronize()
            t = time.perf_counter()
            d = model(x)
            d = d[0] if isinstance(d, tuple) else d
            if device == "cuda":
                torch.cuda.synchronize()
            spent += time.perf_counter() - t
            rows.append(torch.nn.functional.normalize(d.float(), dim=-1).cpu().numpy())
    return np.concatenate(rows), spent / max(len(paths), 1) * 1000.0


def view_angle_deg(r_a: np.ndarray, r_b: np.ndarray) -> float:
    """Angle between the optical axes of two cameras (T_M_Ccv rotations)."""
    a, b = r_a[:, 2], r_b[:, 2]
    return math.degrees(math.acos(float(np.clip(a @ b, -1, 1))))


def retrieval_recall(
    q_desc: np.ndarray,
    db_desc: np.ndarray,
    q_pose: np.ndarray,
    db_pose: np.ndarray,
    q_floor: np.ndarray | None = None,
    db_floor: np.ndarray | None = None,
) -> dict:
    """Recall at KS and the rank-1 wrong-floor rate. Poses are T_M_Ccv."""
    sims = q_desc @ db_desc.T
    top = np.argsort(-sims, axis=1)[:, : max(KS)]
    hits = np.zeros((len(q_desc), max(KS)), dtype=bool)
    for i, row in enumerate(top):
        for r, j in enumerate(row):
            d = np.linalg.norm(q_pose[i][:3, 3] - db_pose[j][:3, 3])
            hits[i, r] = (
                d <= HIT_M
                and view_angle_deg(q_pose[i][:3, :3], db_pose[j][:3, :3]) <= HIT_DEG
            )
    out = {f"recall@{k}": float(hits[:, :k].any(axis=1).mean()) for k in KS}
    if q_floor is not None and db_floor is not None:
        out["rank1_wrong_floor"] = float((db_floor[top[:, 0]] != q_floor).mean())
    return out


def bench_global(
    names: list[str],
    db_paths,
    q_paths,
    db_pose,
    q_pose,
    db_floor=None,
    q_floor=None,
    device="cuda",
) -> dict:
    out = {}
    for name in names:
        model, tf = load_global(name, device)
        db, _ = describe(model, tf, db_paths, device)
        q, ms = describe(model, tf, q_paths, device, batch=1)
        out[name] = {
            **retrieval_recall(q, db, q_pose, db_pose, q_floor, db_floor),
            "ms_per_image": ms,
            "dim": int(q.shape[1]),
        }
        print("global", name, json.dumps(out[name]))
        del model
    return out


def write_queries(rows: list[dict], qdir: Path, width: int) -> list[dict]:
    """Query JPEGs at the routine size with scaled intrinsics."""
    from PIL import Image

    qdir.mkdir(parents=True, exist_ok=True)
    out = []
    for r in rows:
        fx, fy, cx, cy, w, h = r["intrinsics"]
        s = width / w
        name = r["id"].replace("/", "_") + ".jpg"
        with Image.open(r["image"]) as im:
            im.convert("RGB").resize((width, round(h * s)), Image.BOX).save(
                qdir / name, quality=90
            )
        out.append(
            {
                "name": name,
                "w": width,
                "h": round(h * s),
                "fx": fx * s,
                "fy": fy * s,
                "cx": cx * s,
                "cy": cy * s,
                "T_M_Ccv": np.asarray(r["T_M_Ccv"]).reshape(4, 4),
            }
        )
    return out


def run_s2(
    map_dir: Path,
    gt_dir: Path,
    out: Path,
    spacing_m: float,
    width: int,
    globals_: list[str],
    locals_: list[str],
) -> dict:
    from beliefnav_eval.localize_eval import spaced

    data_root = Path.home() / "bn-data"
    rows = [
        json.loads(line)
        for line in (gt_dir / "gt.jsonl").read_text().splitlines()
        if line.strip()
    ]
    qs = write_queries(spaced(rows, spacing_m), out / "queries", width)
    kfs = [
        json.loads(line)
        for line in (map_dir / "keyframes.jsonl").read_text().splitlines()
        if line.strip()
    ]
    db_paths = [str(data_root / k["image"]) for k in kfs]
    db_pose = np.array([np.asarray(k["T_M_cam_cv"]).reshape(4, 4) for k in kfs])
    db_floor = np.array([k["floor"] for k in kfs])
    q_paths = [str(out / "queries" / q["name"]) for q in qs]
    q_pose = np.array([q["T_M_Ccv"] for q in qs])
    q_floor = np.array([r["floor"] for r in spaced(rows, spacing_m)])
    report = {
        "dataset": "s2",
        "queries": len(qs),
        "database": len(kfs),
        "hit": [HIT_M, HIT_DEG],
    }
    report["global"] = bench_global(
        globals_, db_paths, q_paths, db_pose, q_pose, db_floor, q_floor
    )
    if locals_:
        report["local"] = {
            f: pipeline_local(f, map_dir, gt_dir, out, spacing_m) for f in locals_
        }
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def run_lamar(
    run: Path, out: Path, width: int, globals_: list[str], locals_: list[str]
) -> dict:
    import pycolmap

    from beliefnav_map import features, keyframes

    st = run / "stages"
    model = st / "reconstruct" / "model"
    rec = pycolmap.Reconstruction(str(model))
    kfs = keyframes.read(st / "keyframes" / "keyframes.jsonl")
    root, names = features.image_names(kfs)
    by = dict(zip(names, kfs, strict=True))
    imgs = [rec.image(i) for i in rec.reg_image_ids()]
    sessions = sorted(
        {by[i.name].session for i in imgs},
        key=lambda s: -sum(by[i.name].session == s for i in imgs),
    )
    db_s, q_s = sessions[0], sessions[1]

    def pose(img):
        t = np.eye(4)
        t[:3, :3] = img.cam_from_world().rotation.matrix().T
        t[:3, 3] = img.projection_center()
        return t

    db = [i for i in imgs if by[i.name].session == db_s]
    qi = [i for i in imgs if by[i.name].session == q_s]

    def intrinsics(img) -> list[float]:
        cam = rec.camera(img.camera_id)
        p = list(cam.params)
        if cam.model.name.startswith("SIMPLE"):
            fx = fy = p[0]
            cx, cy = p[1], p[2]
        else:
            fx, fy, cx, cy = p[:4]
        return [fx, fy, cx, cy, cam.width, cam.height]

    rows = [
        {
            "id": by[i.name].id,
            "image": str(root / i.name),
            "T_M_Ccv": pose(i).reshape(16).tolist(),
            "intrinsics": intrinsics(i),
        }
        for i in qi
    ]
    qs = write_queries(rows, out / "queries", width)
    db_paths = [str(root / i.name) for i in db]
    db_pose = np.array([pose(i) for i in db])
    q_paths = [str(out / "queries" / q["name"]) for q in qs]
    q_pose = np.array([q["T_M_Ccv"] for q in qs])
    report = {
        "dataset": "lamar_cab",
        "database_session": db_s,
        "query_session": q_s,
        "queries": len(qs),
        "database": len(db),
        "hit": [HIT_M, HIT_DEG],
    }
    report["global"] = bench_global(globals_, db_paths, q_paths, db_pose, q_pose)
    if locals_:
        report["local"] = "compared on S2 only, through the localization pipeline"
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s2 = sub.add_parser("s2")
    s2.add_argument("--map", type=Path, required=True)
    s2.add_argument("--gt", type=Path, required=True)
    la = sub.add_parser("lamar")
    la.add_argument("--run", type=Path, required=True)
    for p in (s2, la):
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--width", type=int, default=640)
        p.add_argument("--global-models", default="megaloc,salad,boq")
        p.add_argument("--local-features", default="aliked,superpoint")
    s2.add_argument("--spacing", type=float, default=2.0)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    g = [x for x in a.global_models.split(",") if x]
    loc = [x for x in a.local_features.split(",") if x]
    rep = (
        run_s2(a.map, a.gt, a.out, a.spacing, a.width, g, loc)
        if a.cmd == "s2"
        else run_lamar(a.run, a.out, a.width, g, loc)
    )
    print(json.dumps(rep, indent=1))
    return 0


# Local features inside the localization pipeline (S9.4): hloc's
# triangulation produced empty models with pycolmap 4, so each feature's map
# is triangulated here at the map's fixed poses and the queries go through
# the server's own Localizer.


class FeatureModels:
    """The Localizer's model interface with one local feature type."""

    def __init__(self, feature: str, device: str = "cuda"):
        import torch
        from lightglue import ALIKED, LightGlue, SuperPoint

        from beliefnav_api.localize.models import GpuModels

        torch.backends.cudnn.benchmark = False
        base = GpuModels.__new__(GpuModels)
        from beliefnav_map import features

        base.cfg = FeatureConfig()
        base.device = device
        base._features = features
        base.megaloc, base.tf = features.load_global_model(base.cfg, device)
        n = FeatureConfig().local_max_keypoints
        base.aliked = (
            (
                ALIKED(max_num_keypoints=n)
                if feature == "aliked"
                else SuperPoint(max_num_keypoints=n)
            )
            .eval()
            .to(device)
        )
        base.matcher = LightGlue(features=feature).eval().to(device)
        self.m = base

    def describe(self, image, turns):
        return self.m.describe(image, turns)

    def local(self, rgb, turns):
        return self.m.local(rgb, turns)

    def match(self, query, keyframes):
        return self.m.match(query, keyframes)


def triangulate_tracks(
    poses: list[np.ndarray],
    intr: list[tuple],
    kps: list[np.ndarray],
    pairs: list[tuple[int, int, np.ndarray]],
    max_px: float = 4.0,
    min_angle_deg: float = 2.0,
) -> tuple[list[np.ndarray], dict[int, np.ndarray]]:
    """Tracks from pairwise matches (union-find) triangulated at fixed poses
    (T_M_Ccv); a point is kept when it lies in front of every view and
    reprojects within ``max_px`` in all of them. Returns per-image point
    ids per keypoint (-1 for none) and the points."""
    parent: dict[tuple[int, int], tuple[int, int]] = {}

    def find(a):
        while parent.get(a, a) != a:
            parent[a] = parent.get(parent[a], parent[a])
            a = parent[a]
        return a

    for i, j, m in pairs:
        for a, b in m:
            ra, rb = find((i, int(a))), find((j, int(b)))
            if ra != rb:
                parent[ra] = rb
    tracks: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for node in list(parent):
        tracks.setdefault(find(node), []).append(node)
    point_ids = [np.full(len(k), -1, dtype=np.int64) for k in kps]
    xyz: dict[int, np.ndarray] = {}
    pid = 0
    for members in tracks.values():
        views = {}
        for i, a in members:
            views.setdefault(i, a)  # one keypoint per image
        if len(views) < 2:
            continue
        rows, cams = [], []
        for i, a in views.items():
            t = np.linalg.inv(poses[i])  # cam_from_world
            fx, fy, cx, cy = intr[i][:4]
            k = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1]])
            p = k @ t[:3]
            u, v = kps[i][a]
            rows += [u * p[2] - p[0], v * p[2] - p[1]]
            cams.append((i, a, p, poses[i][:3, 3]))
        _, _, vt = np.linalg.svd(np.asarray(rows))
        x = vt[-1]
        if abs(x[3]) < 1e-12:
            continue
        x = x[:3] / x[3]
        ok = True
        dirs = []
        for i, a, p, c in cams:
            h = p @ np.append(x, 1.0)
            if h[2] <= 0 or np.linalg.norm(h[:2] / h[2] - kps[i][a]) > max_px:
                ok = False
                break
            dirs.append((x - c) / np.linalg.norm(x - c))
        if not ok:
            continue
        ang = max(
            math.degrees(math.acos(np.clip(d1 @ d2, -1, 1)))
            for n1, d1 in enumerate(dirs)
            for d2 in dirs[n1 + 1 :]
        )
        if ang < min_angle_deg:
            continue
        for i, a, _, _ in cams:
            point_ids[i][a] = pid
        xyz[pid] = x
        pid += 1
    return point_ids, xyz


def feature_map(feature: str, map_dir: Path, floor: int = 5):
    """``feature``'s map of ``floor`` triangulated at the published map's
    poses (equally built for every feature): the index, the models, the
    keyframe upright turns and build facts."""
    import pycolmap
    from PIL import Image

    from beliefnav_api.localize.index import MapIndex
    from beliefnav_core.config import LocalizationConfig
    from beliefnav_map.features import upright_turns

    data_root = Path.home() / "bn-data"
    base = MapIndex.load(map_dir, LocalizationConfig(preload_local_features=False))
    run_kf = {}
    for line in (
        (data_root / "mapping_runs/s7_pj_join/stages/keyframes/keyframes.jsonl")
        .read_text()
        .splitlines()
    ):
        if line.strip():
            k = json.loads(line)
            run_kf[k["image"].split("stages/keyframes/images/")[-1]] = k
    rows = {
        json.loads(line)["image"]: json.loads(line)
        for line in (map_dir / "keyframes.jsonl").read_text().splitlines()
        if line.strip()
    }
    sel = [j for j, f in enumerate(base.floors) if f == floor]
    models = FeatureModels(feature)
    t0 = time.time()
    feats, poses, intr, kf_turns = [], [], [], []
    for j in sel:
        name = base.names[j]
        r = rows[name]
        k = run_kf.get(name.split("stages/keyframes/images/")[-1])
        turns = (
            upright_turns(np.asarray(k["T_A_Cgl"]).reshape(4, 4))
            if k and k.get("T_A_Cgl")
            else 0
        )
        kf_turns.append(turns)
        with Image.open(data_root / name) as im:
            feats.append(models.local(np.asarray(im.convert("RGB")), turns))
        poses.append(np.asarray(r["T_M_cam_cv"]).reshape(4, 4))
        intr.append(tuple(r["intrinsics"]))
    t_extract = time.time() - t0
    # Covisible pairs from the map: the 10 keyframes sharing most points.
    rec = pycolmap.Reconstruction(str(map_dir / "sfm"))
    by_name = {img.name: img for img in rec.images.values()}
    seen_by: dict[int, list[int]] = {}
    for n, j in enumerate(sel):
        for p in by_name[base.names[j]].points2D:
            if p.has_point3D():
                seen_by.setdefault(p.point3D_id, []).append(n)
    from collections import Counter

    pairs_idx = set()
    for n in range(len(sel)):
        cnt = Counter()
        for p in by_name[base.names[sel[n]]].points2D:
            if p.has_point3D():
                cnt.update(m for m in seen_by[p.point3D_id] if m != n)
        for m, _ in cnt.most_common(10):
            pairs_idx.add((min(n, m), max(n, m)))
    t0 = time.time()
    pairs = []
    by_first: dict[int, list[int]] = {}
    for a, b in sorted(pairs_idx):
        by_first.setdefault(a, []).append(b)
    for a, bs in by_first.items():
        for b, m in zip(
            bs, models.match(feats[a], [feats[b] for b in bs]), strict=True
        ):
            pairs.append((a, b, m))
    t_match = time.time() - t0
    point_ids, xyz = triangulate_tracks(
        poses, intr, [f["keypoints"] for f in feats], pairs
    )
    ix = MapIndex(
        map_version=base.map_version,
        names=[base.names[j] for j in sel],
        desc=base.desc[sel],
        floors=base.floors[sel],
        places=[base.places[j] for j in sel],
        centers=base.centers[sel],
        point_ids=point_ids,
        xyz=xyz,
        nodes=base.nodes,
        floor_y=base.floor_y,
        local_h5=None,
        cache_size=1,
    )
    ix._stored = {
        n: (
            f["keypoints"],
            np.ascontiguousarray(f["descriptors"], np.float16),
            f["image_size"],
        )
        for n, f in enumerate(feats)
    }
    info = {
        "map_points": len(xyz),
        "keyframes": len(sel),
        "pairs": len(pairs),
        "extract_s": t_extract,
        "match_s": t_match,
    }
    return ix, models, kf_turns, info


def pipeline_local(
    feature: str,
    map_dir: Path,
    gt_dir: Path,
    out: Path,
    spacing_m: float,
    floor: int = 5,
) -> dict:
    """``feature``'s map of ``floor`` (``feature_map``) and the held-out
    queries localized on it by the server pipeline."""
    from beliefnav_api.localize.pipeline import Localizer
    from beliefnav_core.config import LocalizationConfig
    from beliefnav_eval.localize_eval import evaluate, judge, query, spaced

    ix, models, _, info = feature_map(feature, map_dir, floor)
    loc = Localizer(ix, models, LocalizationConfig())
    gt = [
        json.loads(line)
        for line in (gt_dir / "gt.jsonl").read_text().splitlines()
        if line.strip()
    ]
    qs = spaced(gt, spacing_m)
    sig = {r["id"]: r["sigma_m"] for r in qs}
    results = []
    for r in qs:
        jpeg, meta = query(r, 640, 90)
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
            }
        )
    m = evaluate(results[1:])
    m.update({"feature": feature, **info})
    print(
        "pipeline",
        feature,
        json.dumps({k: v for k, v in m.items() if k not in ("latency_ms",)}),
        m["latency_ms"],
    )
    return m


if __name__ == "__main__":
    raise SystemExit(main())
