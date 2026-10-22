"""Map features (S7.3, P2.2; docs/08 §4.2).

- Local: ALIKED keypoints and descriptors, at most 2,048 per keyframe. ALIKED
  is not rotation invariant, so each image is first turned by a multiple of
  90 degrees until ARCore's gravity points down in it; the keypoints are then
  mapped back to the original pixels, so the camera intrinsics stay as
  recorded. Stored as ``local.h5`` in hloc's layout (one group per image name
  relative to ``root``), so hloc's matcher and reconstruction read it.
- Global: MegaLoc descriptors, one row per keyframe in ``global.npy``
  (float16), in the order of ``global_ids.json``.

GPU work is imported lazily, so the geometry here is testable without torch.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import numpy as np

from beliefnav_core.config import FeatureConfig
from beliefnav_map.keyframes import Keyframe


def turns_for(kf: Keyframe, cfg: FeatureConfig) -> int:
    """No turn without a gravity estimate (a plain video is taken upright)."""
    if not cfg.upright or kf.T_A_Cgl is None:
        return 0
    return upright_turns(np.asarray(kf.T_A_Cgl))


def upright_turns(t_a_cgl: np.ndarray) -> int:
    """Quarter turns ``k`` for ``np.rot90(image, k)`` (counter-clockwise) that
    bring world up closest to the image's up.

    World up in the C_gl camera is ``R^T e_y``; in the image, x runs right and
    y runs down, so up appears as (u_x, -u_y). Its angle from image-up,
    measured clockwise, says how far the picture is turned."""
    r = np.asarray(t_a_cgl, dtype=np.float64).reshape(4, 4)[:3, :3]
    up = r.T @ np.array([0.0, 1.0, 0.0])
    angle = math.degrees(math.atan2(up[0], up[1]))  # 0 when up is image-up
    return round(angle / 90.0) % 4


def unrotate_points(xy: np.ndarray, k: int, w: int, h: int) -> np.ndarray:
    """Map points from ``np.rot90(img, k)`` back to the original image of
    size ``w`` x ``h``, in pixel-edge coordinates (pixel i spans [i, i + 1)).

    One counter-clockwise turn sends (x, y) in a W-wide image to (y, W - x);
    the turns are undone last to first."""
    k %= 4
    sizes = [(w, h)]
    for _ in range(k):
        sw, sh = sizes[-1]
        sizes.append((sh, sw))
    pts = np.array(xy, dtype=np.float64)
    for step in range(k, 0, -1):
        prev_w, _ = sizes[step - 1]
        x, y = pts[:, 0].copy(), pts[:, 1].copy()
        pts[:, 0] = prev_w - y
        pts[:, 1] = x
    return pts


def image_names(keyframes: list[Keyframe]) -> tuple[Path, list[str]]:
    root = Path(os.path.commonpath([k.image for k in keyframes]))
    if root.is_file():
        root = root.parent
    return root, [str(Path(k.image).relative_to(root)) for k in keyframes]


def load_local_model(cfg: FeatureConfig, device: str):
    from lightglue import ALIKED

    return ALIKED(max_num_keypoints=cfg.local_max_keypoints).eval().to(device)


def local_features(
    model, rgb: np.ndarray, k: int, cfg: FeatureConfig, device: str
) -> dict[str, np.ndarray]:
    """ALIKED keypoints of an image turned upright by ``k`` quarter turns,
    returned in the original image's pixels (keypoints N x 2, scores N,
    descriptors N x D, image_size [w, h]). Used by mapping and by the
    localization service, so both see the same features."""
    import torch
    from PIL import Image

    h, w = rgb.shape[:2]
    img = np.array(np.rot90(rgb, k))  # a writable copy for torch
    th, tw = img.shape[:2]
    scale = min(1.0, cfg.local_resize_max / max(th, tw))
    if scale < 1.0:
        img = np.array(
            Image.fromarray(img).resize(
                (round(tw * scale), round(th * scale)), Image.BILINEAR
            )
        )
    x = torch.from_numpy(img).permute(2, 0, 1).float().div(255.0)[None].to(device)
    with torch.inference_mode():
        f = model.extract(x)
    kp = f["keypoints"][0].cpu().numpy().astype(np.float64)
    # Back to the turned image at full size, then to the original image.
    kp = (kp + 0.5) / scale - 0.5
    kp = unrotate_points(kp + 0.5, k, w, h) - 0.5
    return {
        "keypoints": kp.astype(np.float32),
        "keypoint_scores": f["keypoint_scores"][0].cpu().numpy(),
        "descriptors": f["descriptors"][0].cpu().numpy(),
        "image_size": np.array([w, h]),
        "uncertainty": 1.0 / scale,
    }


def extract_local(keyframes: list[Keyframe], cfg: FeatureConfig, out: Path) -> dict:
    import h5py
    import torch
    from PIL import Image

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = load_local_model(cfg, device)
    root, names = image_names(keyframes)
    counts, turns = [], {0: 0, 1: 0, 2: 0, 3: 0}
    with h5py.File(out / "local.h5", "w", libver="latest") as fd:
        for kf, name in zip(keyframes, names, strict=True):
            with Image.open(kf.image) as im:
                rgb = np.asarray(im.convert("RGB"))
            k = turns_for(kf, cfg)
            turns[k] += 1
            f = local_features(model, rgb, k, cfg, device)
            grp = fd.create_group(name)
            grp.create_dataset("keypoints", data=f["keypoints"])
            grp.create_dataset(
                "keypoint_scores", data=f["keypoint_scores"].astype(np.float16)
            )
            grp.create_dataset(
                "descriptors", data=f["descriptors"].T.astype(np.float16)
            )
            grp.create_dataset("image_size", data=f["image_size"])
            grp["keypoints"].attrs["uncertainty"] = f["uncertainty"]
            counts.append(len(f["keypoints"]))
    return {
        "root": str(root),
        "keypoints_median": float(np.median(counts)),
        "keypoints_min": int(np.min(counts)),
        "upright_turns": turns,
    }


def load_global_model(cfg: FeatureConfig, device: str):
    import torch
    import torchvision.transforms as tv

    model = torch.hub.load(cfg.megaloc_hub, "get_trained_model", trust_repo=True)
    tf = tv.Compose(
        [
            tv.Resize((cfg.megaloc_size, cfg.megaloc_size)),
            tv.ToTensor(),
            tv.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )
    return model.eval().to(device), tf


def global_descriptors(model, tf, images: list, turns: list[int], device: str):
    """Unit MegaLoc descriptors (N x D, float32) of PIL images turned upright."""
    import torch

    batch = [
        tf(im.convert("RGB").rotate(90 * k, expand=True))
        for im, k in zip(images, turns, strict=True)
    ]
    with torch.inference_mode():
        d = model(torch.stack(batch).to(device))
    return torch.nn.functional.normalize(d, dim=-1).cpu().numpy()


def extract_global(keyframes: list[Keyframe], cfg: FeatureConfig, out: Path) -> dict:
    import torch
    from PIL import Image

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, tf = load_global_model(cfg, device)
    rows = []
    for i in range(0, len(keyframes), cfg.batch):
        part = keyframes[i : i + cfg.batch]
        images = []
        for kf in part:
            with Image.open(kf.image) as im:
                images.append(im.convert("RGB"))
        rows.append(
            global_descriptors(
                model, tf, images, [turns_for(kf, cfg) for kf in part], device
            )
        )
    desc = np.concatenate(rows).astype(np.float16)
    np.save(out / "global.npy", desc)
    (out / "global_ids.json").write_text(json.dumps([k.id for k in keyframes]))
    return {"global_dim": int(desc.shape[1])}
