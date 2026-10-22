"""Model benchmark (S9.4, docs/10 P3.4): MegaLoc against SALAD and BoQ for
retrieval, ALIKED against SuperPoint for local features, on our held-out
queries (S2) and on the public LaMAR CAB subset (D-0145).

Retrieval: recall at 1, 5 and 10, a hit being a database image whose
camera lies within ``HIT_M`` and ``HIT_DEG`` of the query's true camera;
on a multi-floor map also the rate of a rank-1 image on the wrong floor;
the time per image.

Local features: each feature's 3D points are triangulated at the same
fixed database poses (hloc), the queries are localized against them with
the same MegaLoc retrieval, and recall at the localization thresholds is
reported with the extraction and matching times. Images are used as
stored (no upright turn) for both features, so neither is favoured.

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
from beliefnav_eval.localize_eval import THRESHOLDS, pose_error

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


def bench_local(
    feature: str,
    ref_model: Path,
    image_root: Path,
    db_names: list[str],
    queries: list[dict],
    retrieval: dict[str, list[str]],
    out: Path,
) -> dict:
    """Triangulate ``feature`` at the fixed poses of ``ref_model`` (database
    images only) and localize the queries; recall at THRESHOLDS."""
    import pycolmap
    from hloc import (
        extract_features,
        localize_sfm,
        match_features,
        pairs_from_covisibility,
        triangulation,
    )

    fconf = dict(extract_features.confs[LOCAL[feature][0]])
    fconf["model"] = {
        **fconf["model"],
        "max_num_keypoints"
        if feature == "aliked"
        else "max_keypoints": FeatureConfig().local_max_keypoints,
    }
    fconf["preprocessing"] = {
        **fconf["preprocessing"],
        "resize_max": FeatureConfig().local_resize_max,
    }
    mconf = match_features.confs[LOCAL[feature][1]]
    work = out / feature
    work.mkdir(parents=True, exist_ok=True)

    ref = pycolmap.Reconstruction(str(ref_model))
    keep = set(db_names)
    for iid in list(ref.reg_image_ids()):
        if ref.image(iid).name not in keep:
            ref.deregister_image(iid)
    ref_dir = work / "reference"
    ref_dir.mkdir(exist_ok=True)
    ref.write(str(ref_dir))

    feats = work / "features.h5"
    extract_features.main(fconf, image_root, feature_path=feats, image_list=db_names)
    pairs_db = work / "pairs_db.txt"
    pairs_from_covisibility.main(ref_dir, pairs_db, num_matched=10)
    m_db = work / "matches_db.h5"
    match_features.main(mconf, pairs_db, features=feats, matches=m_db)
    sfm = work / "sfm"
    triangulation.main(sfm, ref_dir, image_root, pairs_db, feats, m_db)

    qdir = out / "queries"
    q_names = [q["name"] for q in queries]
    t = time.perf_counter()
    extract_features.main(
        fconf, qdir, feature_path=feats, image_list=q_names, overwrite=False
    )
    ms_extract = (time.perf_counter() - t) / max(len(q_names), 1) * 1000.0
    pairs_q = work / "pairs_q.txt"
    pairs_q.write_text("".join(f"{q} {d}\n" for q in q_names for d in retrieval[q]))
    m_q = work / "matches_q.h5"
    t = time.perf_counter()
    match_features.main(mconf, pairs_q, features=feats, matches=m_q)
    n_pairs = sum(len(retrieval[q]) for q in q_names)
    ms_match = (time.perf_counter() - t) / max(n_pairs, 1) * 1000.0
    qlist = work / "queries.txt"
    qlist.write_text(
        "".join(
            f"{q['name']} PINHOLE {q['w']} {q['h']} "
            f"{q['fx']} {q['fy']} {q['cx']} {q['cy']}\n"
            for q in queries
        )
    )
    res = work / "results.txt"
    localize_sfm.main(
        sfm, qlist, pairs_q, feats, m_q, res, covisibility_clustering=False
    )

    est = {}
    for line in res.read_text().splitlines():
        name, *v = line.split()
        qw, qx, qy, qz, tx, ty, tz = map(float, v)
        rot = pycolmap.Rotation3d(np.array([qx, qy, qz, qw])).matrix()
        cfw = np.eye(4)
        cfw[:3, :3] = rot
        cfw[:3, 3] = [tx, ty, tz]
        est[name] = np.linalg.inv(cfw)
    recalls = {}
    for d, a in THRESHOLDS:
        ok = []
        for q in queries:
            e = est.get(q["name"])
            if e is None:
                ok.append(False)
                continue
            em, ea = pose_error(e, q["T_M_Ccv"])
            ok.append(em <= d and ea <= a)
        recalls[f"recall_{d}m_{a:g}deg"] = float(np.mean(ok))
    out_d = {
        **recalls,
        "localized": len(est) / max(len(queries), 1),
        "ms_extract_per_query": ms_extract,
        "ms_match_per_pair": ms_match,
        "db_points": sfm_points(sfm),
    }
    print("local", feature, json.dumps(out_d))
    return out_d


def sfm_points(sfm: Path) -> int:
    import pycolmap

    return pycolmap.Reconstruction(str(sfm)).num_points3D()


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
        # Same MegaLoc retrieval for both features, top 10, on the query's floor.
        model, tf = load_global("megaloc", "cuda")
        db, _ = describe(model, tf, db_paths, "cuda")
        q, _ = describe(model, tf, q_paths, "cuda")
        top = np.argsort(-(q @ db.T), axis=1)[:, :10]
        retrieval = {
            qq["name"]: [kfs[j]["image"] for j in row]
            for qq, row in zip(qs, top, strict=True)
        }
        db_names = [k["image"] for k in kfs if k["floor"] == 5]
        retrieval = {
            k: [n for n in v if n in set(db_names)] or v[:1]
            for k, v in retrieval.items()
        }
        report["local"] = {
            f: bench_local(f, map_dir / "sfm", data_root, db_names, qs, retrieval, out)
            for f in locals_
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
        m, tf = load_global("megaloc", "cuda")
        d_db, _ = describe(m, tf, db_paths, "cuda")
        d_q, _ = describe(m, tf, q_paths, "cuda")
        top = np.argsort(-(d_q @ d_db.T), axis=1)[:, :10]
        retrieval = {
            qq["name"]: [db[j].name for j in row]
            for qq, row in zip(qs, top, strict=True)
        }
        report["local"] = {
            f: bench_local(f, model, root, [i.name for i in db], qs, retrieval, out)
            for f in locals_
        }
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


if __name__ == "__main__":
    raise SystemExit(main())
