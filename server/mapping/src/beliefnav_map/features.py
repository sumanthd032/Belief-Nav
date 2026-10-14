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


def extract_local(keyframes: list[Keyframe], cfg: FeatureConfig, out: Path) -> dict:
    import h5py
    import torch
    from lightglue import ALIKED
    from PIL import Image

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = ALIKED(max_num_keypoints=cfg.local_max_keypoints).eval().to(device)
    root, names = image_names(keyframes)
    counts, turns = [], {0: 0, 1: 0, 2: 0, 3: 0}
    with (
        h5py.File(out / "local.h5", "w", libver="latest") as fd,
        torch.inference_mode(),
    ):
        for kf, name in zip(keyframes, names, strict=True):
            with Image.open(kf.image) as im:
                rgb = np.asarray(im.convert("RGB"))
            h, w = rgb.shape[:2]
            k = turns_for(kf, cfg)
            turns[k] += 1
            img = np.array(np.rot90(rgb, k))  # a writable copy for torch
            th, tw = img.shape[:2]
            scale = min(1.0, cfg.local_resize_max / max(th, tw))
            if scale < 1.0:
                img = np.array(
                    Image.fromarray(img).resize(
                        (round(tw * scale), round(th * scale)), Image.BILINEAR
                    )
                )
            x = (
                torch.from_numpy(img)
                .permute(2, 0, 1)
                .float()
                .div(255.0)[None]
                .to(device)
            )
            f = model.extract(x)
            kp = f["keypoints"][0].cpu().numpy().astype(np.float64)
            # Back to the turned image at full size, then to the original image.
            kp = (kp + 0.5) / scale - 0.5
            kp = unrotate_points(kp + 0.5, k, w, h) - 0.5
            grp = fd.create_group(name)
            grp.create_dataset("keypoints", data=kp.astype(np.float32))
            grp.create_dataset(
                "keypoint_scores",
                data=f["keypoint_scores"][0].cpu().numpy().astype(np.float16),
            )
            grp.create_dataset(
                "descriptors",
                data=f["descriptors"][0].cpu().numpy().T.astype(np.float16),
            )
            grp.create_dataset("image_size", data=np.array([w, h]))
            grp["keypoints"].attrs["uncertainty"] = 1.0 / scale
            counts.append(len(kp))
    return {
        "root": str(root),
        "keypoints_median": float(np.median(counts)),
        "keypoints_min": int(np.min(counts)),
        "upright_turns": turns,
    }


def extract_global(keyframes: list[Keyframe], cfg: FeatureConfig, out: Path) -> dict:
    import torch
    import torchvision.transforms as tv
    from PIL import Image

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = torch.hub.load(cfg.megaloc_hub, "get_trained_model", trust_repo=True)
    model = model.eval().to(device)
    tf = tv.Compose(
        [
            tv.Resize((cfg.megaloc_size, cfg.megaloc_size)),
            tv.ToTensor(),
            tv.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )
    rows = []
    with torch.inference_mode():
        for i in range(0, len(keyframes), cfg.batch):
            batch = []
            for kf in keyframes[i : i + cfg.batch]:
                with Image.open(kf.image) as im:
                    k = turns_for(kf, cfg)
                    batch.append(tf(im.convert("RGB").rotate(90 * k, expand=True)))
            d = model(torch.stack(batch).to(device))
            rows.append(torch.nn.functional.normalize(d, dim=-1).cpu().numpy())
    desc = np.concatenate(rows).astype(np.float16)
    np.save(out / "global.npy", desc)
    (out / "global_ids.json").write_text(json.dumps([k.id for k in keyframes]))
    return {"global_dim": int(desc.shape[1])}
