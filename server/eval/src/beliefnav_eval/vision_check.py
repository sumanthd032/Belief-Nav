"""Vision stack check P0.2 (docs/10): the mapping, matching, pose, retrieval
and OCR building blocks on the server GPU.

Run from ``server/`` on the GPU server, in the gpu environment:
    uv run --group gpu python -m beliefnav_eval.vision_check

Data (outside the repository, ``$BELIEFNAV_DATA/datasets``): ``sacre_coeur/``
from the hloc repository and ``feasibility/`` with the LightGlue and Sacre
Coeur photos of the research archive's feasibility lab. Weights come from
GitHub releases and Hugging Face into ``$HF_HOME`` and the torch hub cache.

The blocks:
1. pycolmap incremental and global mapping on a synthetic 40-image scene.
2. ALIKED and LightGlue on two real photos, verified with PoseLib.
3. PoseLib PnP with 40% outliers in the project's frames: the fix becomes
   ``T_{M<-A}`` through ``beliefnav_core.frames`` and must pass the gravity
   gate (docs/07 §2.4), while the same fix with a 10 degree roll error must not.
4. MegaLoc: same-place photos must be more similar than any cross-place pair.
5. docTR reading a synthetic oblique, blurred door plate.
6. The hloc Sacre Coeur demo (ALIKED, LightGlue, pycolmap) reconstructing
   all mapping images.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import tempfile
import time
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import LocalizationConfig
from beliefnav_core.config.base import Config
from beliefnav_core.paths import repo_root
from beliefnav_eval.reporting import Report, record


class VisionCheckConfig(Config):
    sfm_images: int = 40
    sfm_points: int = 800
    sfm_max_rel_error: float = 0.01
    max_keypoints: int = 2048
    resize: int = 1024
    min_geometric_inliers: int = 200
    pnp_points: int = 600
    pnp_outlier_fraction: float = 0.4
    pnp_pixel_noise: float = 1.0
    pnp_max_reproj_px: float = 4.0
    pnp_max_rot_err_deg: float = 0.5
    pnp_max_pos_err_m: float = 0.05
    wrong_roll_deg: float = 10.0
    megaloc_hub: str = "gmberton/MegaLoc:5fe0dd697c4a70ba3e23607f6716ab3c606b16db"
    megaloc_size: int = 322
    plate_text: str = "CR 504"
    hloc_min_registered_fraction: float = 1.0
    seed: int = 3


def data_root() -> Path:
    return Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()


def _sync() -> None:
    import torch

    torch.cuda.synchronize()


def sfm_synthetic(cfg: VisionCheckConfig) -> dict:
    import pycolmap

    tmp = Path(tempfile.mkdtemp(prefix="bn_sfm_"))
    db_path = tmp / "database.db"
    opts = pycolmap.SyntheticDatasetOptions()
    opts.num_rigs = 1
    opts.num_cameras_per_rig = 1
    opts.num_frames_per_rig = cfg.sfm_images
    opts.num_points3D = cfg.sfm_points
    db = pycolmap.Database.open(db_path)
    gt = pycolmap.synthesize_dataset(opts, db)
    db.close()
    out: dict = {}
    for name, fn in (
        ("incremental", pycolmap.incremental_mapping),
        ("global", pycolmap.global_mapping),
    ):
        od = tmp / name
        od.mkdir()
        t0 = time.perf_counter()
        recs = fn(database_path=db_path, image_path=tmp, output_path=od)
        dt = time.perf_counter() - t0
        rec = max(recs.values(), key=lambda r: r.num_reg_images())
        ids = [i for i in rec.images if i in gt.images]
        src = np.array([rec.images[i].projection_center() for i in ids])
        dst = np.array([gt.images[i].projection_center() for i in ids])
        err = _sim3_residual(src, dst)
        out[name] = {
            "registered": rec.num_reg_images(),
            "points3D": rec.num_points3D(),
            "seconds": round(dt, 2),
            "median_center_err_rel_scene": round(err, 6),
        }
    shutil.rmtree(tmp, ignore_errors=True)
    out["pass"] = all(
        out[k]["registered"] == cfg.sfm_images
        and out[k]["median_center_err_rel_scene"] < cfg.sfm_max_rel_error
        for k in ("incremental", "global")
    )
    return out


def _sim3_residual(src: np.ndarray, dst: np.ndarray) -> float:
    """Median camera-centre error after an Umeyama Sim(3) fit, relative to
    the scene's spread."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s_, d_ = src - mu_s, dst - mu_d
    u, sig, vt = np.linalg.svd(d_.T @ s_ / len(src))
    dm = np.eye(3)
    if np.linalg.det(u @ vt) < 0:
        dm[2, 2] = -1
    r = u @ dm @ vt
    scale = np.trace(np.diag(sig) @ dm) / (s_**2).sum(1).mean()
    err = np.linalg.norm((scale * (r @ s_.T)).T + mu_d - dst, axis=1)
    return float(np.median(err) / np.linalg.norm(d_, axis=1).mean())


def matching(cfg: VisionCheckConfig, assets: Path) -> dict:
    import poselib
    import torch
    from lightglue import ALIKED, LightGlue
    from lightglue.utils import load_image, rbd

    torch.set_grad_enabled(False)
    im0 = load_image(assets / "DSC_0410.JPG", resize=cfg.resize).cuda()
    im1 = load_image(assets / "DSC_0411.JPG", resize=cfg.resize).cuda()
    ext = ALIKED(max_num_keypoints=cfg.max_keypoints).eval().cuda()
    matcher = LightGlue(features="aliked").eval().cuda()
    # One warm-up pass so the timings exclude CUDA start-up.
    matcher({"image0": ext.extract(im0), "image1": ext.extract(im1)})
    _sync()
    t0 = time.perf_counter()
    f0, f1 = ext.extract(im0), ext.extract(im1)
    _sync()
    t1 = time.perf_counter()
    m = matcher({"image0": f0, "image1": f1})
    _sync()
    t2 = time.perf_counter()
    f0, f1, m = rbd(f0), rbd(f1), rbd(m)
    k0 = f0["keypoints"][m["matches"][:, 0]].cpu().numpy()
    k1 = f1["keypoints"][m["matches"][:, 1]].cpu().numpy()
    _, info = poselib.estimate_fundamental(k0, k1, {"max_epipolar_error": 2.0})
    return {
        "keypoints": [int(f0["keypoints"].shape[0]), int(f1["keypoints"].shape[0])],
        "matches": len(k0),
        "geometric_inliers": int(info["num_inliers"]),
        "extract_ms_two_images": round(1e3 * (t1 - t0), 1),
        "match_ms": round(1e3 * (t2 - t1), 1),
        "pass": int(info["num_inliers"]) > cfg.min_geometric_inliers,
    }


def pnp_gravity_gate(cfg: VisionCheckConfig) -> dict:
    import poselib

    rng = np.random.default_rng(cfg.seed)
    gate = math.radians(LocalizationConfig().gravity_gate_deg)
    t_m_a = fr.se3(fr.rot_y(math.radians(30.0)), [5.0, 0.0, 2.0])
    t_a_cgl = fr.se3(
        fr.rot_y(math.radians(40.0)) @ fr.rot_x(math.radians(5.0)), [2.0, 1.5, -3.0]
    )
    t_m_ccv = fr.compose(t_m_a, fr.cv_from_gl(t_a_cgl))
    n = cfg.pnp_points
    pc = np.c_[rng.uniform(-4, 4, n), rng.uniform(-2, 2, n), rng.uniform(2, 15, n)]
    x_m = (t_m_ccv[:3, :3] @ pc.T).T + t_m_ccv[:3, 3]
    fx = fy = 500.0
    cx, cy, w, h = 320.0, 240.0, 640, 480
    uv = np.c_[fx * pc[:, 0] / pc[:, 2] + cx, fy * pc[:, 1] / pc[:, 2] + cy]
    uv += rng.normal(0, cfg.pnp_pixel_noise, (n, 2))
    bad = rng.choice(n, int(cfg.pnp_outlier_fraction * n), replace=False)
    uv[bad] = rng.uniform([0, 0], [w, h], (len(bad), 2))
    cam = {"model": "PINHOLE", "width": w, "height": h, "params": [fx, fy, cx, cy]}
    t0 = time.perf_counter()
    pose, info = poselib.estimate_absolute_pose(
        uv, x_m, cam, {"max_reproj_error": cfg.pnp_max_reproj_px}, {}
    )
    ms = 1e3 * (time.perf_counter() - t0)
    t_ccv_m = fr.se3(pose.R, pose.t)
    meas = fr.alignment_from_fix(t_ccv_m, t_a_cgl)
    rel = fr.compose(fr.se3_inverse(t_m_a), meas)
    rot_err = math.degrees(
        math.acos(max(-1.0, min(1.0, (np.trace(rel[:3, :3]) - 1) / 2)))
    )
    pos_err = float(np.linalg.norm(meas[:3, 3] - t_m_a[:3, 3]))
    tilt_ok = fr.tilt(meas[:3, :3])
    # The same fix with a roll error about the camera's optical axis.
    wrong = fr.compose(
        fr.se3(fr.rot_z(math.radians(cfg.wrong_roll_deg)), [0, 0, 0]), t_ccv_m
    )
    tilt_wrong = fr.tilt(fr.alignment_from_fix(wrong, t_a_cgl)[:3, :3])
    return {
        "inliers": int(info["num_inliers"]),
        "outliers_injected": len(bad),
        "rot_err_deg": round(rot_err, 4),
        "pos_err_m": round(pos_err, 4),
        "tilt_deg": round(math.degrees(tilt_ok), 4),
        "tilt_wrong_deg": round(math.degrees(tilt_wrong), 2),
        "gate_deg": math.degrees(gate),
        "ms": round(ms, 1),
        "pass": bool(
            rot_err < cfg.pnp_max_rot_err_deg
            and pos_err < cfg.pnp_max_pos_err_m
            and tilt_ok < gate <= tilt_wrong
        ),
    }


def megaloc(cfg: VisionCheckConfig, assets: Path) -> dict:
    import torch
    import torchvision.transforms as tv
    from PIL import Image

    torch.set_grad_enabled(False)
    t0 = time.perf_counter()
    model = torch.hub.load(cfg.megaloc_hub, "get_trained_model", trust_repo=True)
    model = model.eval().cuda()
    load_s = time.perf_counter() - t0
    tf = tv.Compose(
        [
            tv.Resize((cfg.megaloc_size, cfg.megaloc_size)),
            tv.ToTensor(),
            tv.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )
    names = ["DSC_0410.JPG", "DSC_0411.JPG", "sacre_coeur1.jpg", "sacre_coeur2.jpg"]
    x = torch.stack([tf(Image.open(assets / n).convert("RGB")) for n in names]).cuda()
    model(x)
    _sync()
    t0 = time.perf_counter()
    d = model(x)
    _sync()
    ms = 1e3 * (time.perf_counter() - t0) / len(names)
    d = torch.nn.functional.normalize(d, dim=-1)
    s = (d @ d.T).cpu().numpy()
    same = [float(s[0, 1]), float(s[2, 3])]
    cross = [float(s[i, j]) for i in (0, 1) for j in (2, 3)]
    return {
        "dim": int(d.shape[1]),
        "same_place_sim": [round(v, 3) for v in same],
        "cross_place_sim_max": round(max(cross), 3),
        "ms_per_image_batch4": round(ms, 1),
        "load_s": round(load_s, 1),
        "pass": min(same) > max(cross),
    }


def ocr_plate(cfg: VisionCheckConfig) -> dict:
    import cv2
    from doctr.models import ocr_predictor

    img = np.full((240, 640, 3), 235, np.uint8)
    cv2.rectangle(img, (40, 40), (600, 200), (40, 40, 40), 6)
    cv2.putText(
        img, cfg.plate_text, (110, 160), cv2.FONT_HERSHEY_SIMPLEX, 3.2,
        (20, 20, 20), 9, cv2.LINE_AA,
    )  # fmt: skip
    src = np.float32([[0, 0], [640, 0], [640, 240], [0, 240]])
    dst = np.float32([[60, 20], [600, 0], [620, 240], [40, 215]])
    img = cv2.warpPerspective(
        img, cv2.getPerspectiveTransform(src, dst), (640, 240),
        borderValue=(200, 200, 200),
    )  # fmt: skip
    img = cv2.GaussianBlur(cv2.resize(img, (320, 120)), (3, 3), 0)
    model = ocr_predictor(pretrained=True).cuda().eval()
    model([img])
    _sync()
    t0 = time.perf_counter()
    res = model([img])
    _sync()
    ms = 1e3 * (time.perf_counter() - t0)
    words = [
        w.value for p in res.pages for b in p.blocks for ln in b.lines for w in ln.words
    ]
    read = "".join(words).upper()
    want = cfg.plate_text.replace(" ", "").upper()
    return {"read": words, "ms": round(ms, 1), "pass": want in read}


def hloc_demo(cfg: VisionCheckConfig, dataset: Path) -> dict:
    from hloc import (
        extract_features,
        match_features,
        pairs_from_exhaustive,
        reconstruction,
    )

    images = dataset / "mapping"
    names = sorted(p.name for p in images.iterdir())
    out_dir = Path(tempfile.mkdtemp(prefix="bn_hloc_"))
    feat_conf = extract_features.confs["aliked-n16"]
    match_conf = match_features.confs["aliked+lightglue"]
    t0 = time.perf_counter()
    feats = extract_features.main(feat_conf, images, out_dir, image_list=names)
    pairs = out_dir / "pairs-exhaustive.txt"
    pairs_from_exhaustive.main(pairs, image_list=names)
    matches = match_features.main(match_conf, pairs, feat_conf["output"], out_dir)
    t1 = time.perf_counter()
    rec = reconstruction.main(out_dir / "sfm", images, pairs, feats, matches)
    t2 = time.perf_counter()
    res = {
        "images": len(names),
        "registered": rec.num_reg_images(),
        "points3D": rec.num_points3D(),
        "mean_reproj_px": round(float(rec.compute_mean_reprojection_error()), 3),
        "features_and_matching_s": round(t1 - t0, 1),
        "reconstruction_s": round(t2 - t1, 1),
    }
    shutil.rmtree(out_dir, ignore_errors=True)
    res["pass"] = res["registered"] >= cfg.hloc_min_registered_fraction * res["images"]
    return res


def run(cfg: VisionCheckConfig, report_dir: Path) -> dict:
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available: is the gpu group installed?")
    assets = data_root() / "datasets/feasibility"
    blocks = {
        "sfm_pycolmap": lambda: sfm_synthetic(cfg),
        "match_aliked_lightglue": lambda: matching(cfg, assets),
        "pnp_gravity_gate": lambda: pnp_gravity_gate(cfg),
        "retrieval_megaloc": lambda: megaloc(cfg, assets),
        "ocr_doctr": lambda: ocr_plate(cfg),
        "hloc_sacre_coeur": lambda: hloc_demo(
            cfg, data_root() / "datasets/sacre_coeur"
        ),
    }
    res: dict = {"gpu": torch.cuda.get_device_name(0), "torch": torch.__version__}
    for name, fn in blocks.items():
        try:
            res[name] = fn()
        except Exception as e:  # recorded, not hidden: one failure keeps the rest
            res[name] = {"error": repr(e)[:400], "pass": False}
        print(name, json.dumps(res[name], default=str), flush=True)
    res["peak_vram_mib"] = torch.cuda.max_memory_allocated() // 2**20
    res["pass"] = all(res[k]["pass"] for k in blocks)
    record(
        "E-05-02",
        {"vision_check": cfg, "localization": LocalizationConfig()},
        res,
        {"data": "synthetic scenes, feasibility photos, hloc Sacre Coeur"},
    )
    rep = Report()
    rep.add(
        "## E-05-02 Vision stack check (P0.2)",
        "",
        f"{res['gpu']}, torch {res['torch']}; peak VRAM allocated by PyTorch "
        f"{res['peak_vram_mib']} MiB.",
        "",
    )
    rep.table(
        ["block", "result", "pass"],
        [[name, _summary(res[name]), res[name]["pass"]] for name in blocks],
    )
    text = "\n".join(rep.lines)
    (report_dir / "step05_vision.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return res


def _summary(r: dict) -> str:
    return "; ".join(f"{k} {v}" for k, v in r.items() if k != "pass")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    args = parser.parse_args()
    run(VisionCheckConfig(), args.report_dir)


if __name__ == "__main__":
    main()
