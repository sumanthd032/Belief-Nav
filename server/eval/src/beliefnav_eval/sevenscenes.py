"""S6.4 check of the server localization stack on 7-Scenes (D-0105).

hloc's 7-Scenes pipeline (sparse, the "sfm" row of hloc's results table) with
the server's features and matcher in place of SuperPoint and SuperGlue: ALIKED
(the ``FeatureConfig`` keypoint budget and resize) and LightGlue. The
reference SfM models and DenseVLAD pairs are hloc's (courtesy of T. Sattler).

Data layout, from hloc's 7-Scenes README, under ``--dataset``:
``<scene>/seq-XX/*.color.png``, ``7scenes_sfm_triangulated/<scene>/triangulated``,
``7scenes_densevlad_retrieval_top_10/<scene>_top10.txt``.

Run from ``server/`` with the GPU environment:
    uv run --group gpu python -m beliefnav_eval.sevenscenes \\
        --dataset ~/bn-data/datasets/7scenes --out ~/bn-data/experiments/E-06-05
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from beliefnav_core.config import FeatureConfig, MatchConfig

SCENES = ("chess", "fire", "heads", "office", "pumpkin", "redkitchen", "stairs")

# hloc's README, "SuperPoint+SuperGlue (sfm)": median cm / degrees.
PUBLISHED_SP_SG_SFM = {
    "chess": (2, 0.84),
    "fire": (2, 0.93),
    "heads": (1, 0.74),
    "office": (3, 0.92),
    "pumpkin": (5, 1.27),
    "redkitchen": (4, 1.40),
    "stairs": (5, 1.47),
}
RECALL_CM, RECALL_DEG = 5.0, 5.0


def errors(
    gt_model: Path, results: Path, test_list: Path
) -> tuple[np.ndarray, np.ndarray]:
    """Translation (m) and rotation (deg) errors of every test image, as in
    hloc's Cambridge ``evaluate``; a missing pose counts as a failure."""
    import pycolmap

    pred = {}
    for line in results.read_text().split("\n"):
        if line.strip():
            name, *v = line.split()
            q, t = np.array(v[:4], float), np.array(v[4:], float)
            rot = pycolmap.Rotation3d(np.r_[q[1:], q[0]]).matrix()  # xyzw
            pred[name] = (rot, t)
    rec = pycolmap.Reconstruction(str(gt_model))
    by_name = {img.name: img for img in rec.images.values()}
    et, er = [], []
    for name in test_list.read_text().split():
        if name not in pred:
            et.append(np.inf)
            er.append(180.0)
            continue
        cw = by_name[name].cam_from_world()
        r_gt, t_gt = cw.rotation.matrix(), np.asarray(cw.translation)
        r, t = pred[name]
        et.append(float(np.linalg.norm(-r_gt.T @ t_gt + r.T @ t)))
        c = np.clip((np.trace(r_gt.T @ r) - 1) / 2, -1.0, 1.0)
        er.append(float(np.degrees(np.arccos(c))))
    return np.array(et), np.array(er)


def run_scene(dataset: Path, scene: str, out: Path, num_covis: int) -> dict:
    import importlib

    from hloc import (
        extract_features,
        localize_sfm,
        match_features,
        pairs_from_covisibility,
        triangulation,
    )
    from hloc.pipelines.Cambridge.utils import create_query_list_with_intrinsics

    # The package name starts with a digit, so it cannot be imported directly.
    utils = importlib.import_module("hloc.pipelines.7Scenes.utils")
    fcfg, mcfg = FeatureConfig(), MatchConfig()
    images = dataset / scene
    gt_dir = dataset / "7scenes_sfm_triangulated" / scene / "triangulated"
    retrieval = dataset / "7scenes_densevlad_retrieval_top_10" / f"{scene}_top10.txt"
    outputs = out / scene
    outputs.mkdir(parents=True, exist_ok=True)
    ref_sift = outputs / "sfm_sift"
    ref_sfm = outputs / "sfm_aliked+lightglue"
    query_list = outputs / "query_list_with_intrinsics.txt"
    test_list = gt_dir / "list_test.txt"
    results = outputs / "results_sparse.txt"

    feature_conf = {
        "output": f"feats-aliked-n{fcfg.local_max_keypoints}-r{fcfg.local_resize_max}",
        "model": {
            "name": "aliked",
            "model_name": "aliked-n16",
            "max_num_keypoints": fcfg.local_max_keypoints,
        },
        "preprocessing": {
            "globs": ["*.color.png"],
            "grayscale": False,
            "resize_max": fcfg.local_resize_max,
        },
    }
    matcher_conf = match_features.confs[mcfg.matcher]
    if not results.exists():
        utils.create_reference_sfm(gt_dir, ref_sift, test_list)
        create_query_list_with_intrinsics(gt_dir, query_list, test_list)
        features = extract_features.main(feature_conf, images, outputs, as_half=True)
        sfm_pairs = outputs / f"pairs-db-covis{num_covis}.txt"
        pairs_from_covisibility.main(ref_sift, sfm_pairs, num_matched=num_covis)
        sfm_matches = match_features.main(
            matcher_conf, sfm_pairs, feature_conf["output"], outputs
        )
        triangulation.main(ref_sfm, ref_sift, images, sfm_pairs, features, sfm_matches)
        loc_matches = match_features.main(
            matcher_conf, retrieval, feature_conf["output"], outputs
        )
        localize_sfm.main(
            ref_sfm,
            query_list,
            retrieval,
            features,
            loc_matches,
            results,
            covisibility_clustering=False,
            prepend_camera_name=True,
        )
    et, er = errors(gt_dir, results, test_list)
    pub_cm, pub_deg = PUBLISHED_SP_SG_SFM[scene]
    return {
        "queries": len(et),
        "median_cm": float(100 * np.median(et)),
        "median_deg": float(np.median(er)),
        "recall_5cm_5deg": float(np.mean((100 * et <= RECALL_CM) & (er <= RECALL_DEG))),
        "published_median_cm": pub_cm,
        "published_median_deg": pub_deg,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--scenes", nargs="+", default=list(SCENES), choices=SCENES)
    ap.add_argument("--num-covis", type=int, default=30)
    args = ap.parse_args(argv)
    rows = {}
    for scene in args.scenes:
        rows[scene] = run_scene(
            args.dataset.expanduser(), scene, args.out, args.num_covis
        )
    fcfg, mcfg = FeatureConfig(), MatchConfig()
    doc = {
        "configs": {"features": fcfg.model_dump(), "matches": mcfg.model_dump()},
        "published": "hloc README, SuperPoint+SuperGlue (sfm)",
        "scenes": rows,
    }
    (args.out / "metrics.json").write_text(json.dumps(doc, indent=2) + "\n")
    print(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
