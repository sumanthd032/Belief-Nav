"""Low-texture fallback (docs/06 §3.3, S9.7): dense matching with RoMa v2
between the query and its best retrieved keyframes, the keyframe side of
each match lifted to 3D, then the same gravity-checked PnP.

Two lifts are offered: through the keyframe's stored ARCore depth (pixels
of confidence at least ``fallback_depth_min_conf``), or by snapping the
match to the nearest keyframe keypoint that has a 3D point (within
``fallback_snap_px``). Depth is exported once per map version into
``$BELIEFNAV_DATA/localization/<map_version>/depth`` (``export_depth``)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from beliefnav_api.localize.index import MapIndex


def export_depth(
    vdir: Path, sessions: Path, out: Path, max_dt_ms: float = 100.0
) -> dict:
    """Depth (metres, float16) and confidence (uint8) of every keyframe of a
    map version, from the sessions' ARCore depth images, in ``out`` as one
    file per keyframe with depth (``depth_name``)."""
    from PIL import Image

    out.mkdir(parents=True, exist_ok=True)
    rows = [
        json.loads(line)
        for line in (vdir / "keyframes.jsonl").read_text().splitlines()
        if line.strip()
    ]
    names: dict[str, np.ndarray] = {}
    found = 0
    for r in rows:
        d = sessions / f"session_{r['session']}" / "depth"
        if r["session"] not in names:
            t = (
                [int(p.stem) for p in d.glob("*.png") if p.stem.isdigit()]
                if d.is_dir()
                else []
            )
            names[r["session"]] = np.array(sorted(t), dtype=np.int64)
        ts = names[r["session"]]
        if not len(ts):
            continue
        j = int(np.argmin(np.abs(ts - r["t_ns"])))
        if abs(int(ts[j]) - r["t_ns"]) > max_dt_ms * 1e6:
            continue
        if not (d / f"{ts[j]}_conf.png").exists():
            continue  # no confidence: the depth cannot be trusted
        depth = np.asarray(Image.open(d / f"{ts[j]}.png"), dtype=np.float32) / 1000.0
        conf = np.asarray(Image.open(d / f"{ts[j]}_conf.png"), dtype=np.uint8)
        np.savez_compressed(
            out / depth_name(r["image"]), depth=depth.astype(np.float16), conf=conf
        )
        found += 1
    return {"keyframes": len(rows), "with_depth": found}


def depth_name(image: str) -> str:
    return image.replace("/", "__") + ".npz"


def lift_depth(
    kp: np.ndarray,
    depth: np.ndarray,
    conf: np.ndarray,
    intrinsics: tuple[float, float, float, float, int, int],
    t_m_ccv: np.ndarray,
    min_conf: int,
) -> tuple[np.ndarray, np.ndarray]:
    """3D points in M of keyframe pixels ``kp`` (full image pixels) through a
    low-resolution depth image; returns (points, mask of lifted pixels)."""
    fx, fy, cx, cy, w, h = intrinsics
    dh, dw = depth.shape
    u = np.clip(((kp[:, 0] + 0.5) * dw / w).astype(int), 0, dw - 1)
    v = np.clip(((kp[:, 1] + 0.5) * dh / h).astype(int), 0, dh - 1)
    z = depth[v, u].astype(np.float64)
    ok = (z > 0.2) & (conf[v, u] >= min_conf)
    xc = np.stack([(kp[:, 0] - cx) / fx * z, (kp[:, 1] - cy) / fy * z, z], axis=1)
    pts = xc @ t_m_ccv[:3, :3].T + t_m_ccv[:3, 3]
    return pts, ok


def lift_snap(
    kp: np.ndarray, index: MapIndex, j: int, radius_px: float
) -> tuple[np.ndarray, np.ndarray]:
    """3D points of keyframe pixels ``kp`` from the nearest keyframe keypoint
    with a 3D point within ``radius_px``."""
    from scipy.spatial import cKDTree

    f = index.local(j)
    pid = index.point_ids[j]
    have = np.where(pid >= 0)[0]
    pts = np.zeros((len(kp), 3))
    ok = np.zeros(len(kp), dtype=bool)
    if not len(have):
        return pts, ok
    tree = cKDTree(f["keypoints"][have])
    d, n = tree.query(kp)
    ok = d <= radius_px
    for i in np.where(ok)[0]:
        pts[i] = index.xyz[int(pid[have[n[i]]])]
    return pts, ok


class DenseFallback:
    """Correspondences for the pipeline's fallback (``Localizer.fallback``):
    RoMa matches between the query and keyframe ``j``, the keyframe side
    lifted by ``fallback_method``."""

    def __init__(self, vdir: Path, roma: Roma, depth_dir: Path | None, data_root: Path):
        self.roma = roma
        self.depth_dir = depth_dir
        self.data_root = data_root
        self.rows = {
            r["image"]: r
            for r in (
                json.loads(line)
                for line in (vdir / "keyframes.jsonl").read_text().splitlines()
                if line.strip()
            )
        }

    def correspondences(
        self, query, j: int, index: MapIndex, cfg
    ) -> tuple[np.ndarray, np.ndarray]:
        from PIL import Image

        name = index.names[j]
        r = self.rows[name]
        with Image.open(self.data_root / name) as im:
            kf = im.convert("RGB")
        kq, kk, _ = self.roma.match(query, kf, cfg.fallback_samples)
        if cfg.fallback_method == "depth":
            path = self.depth_dir / depth_name(name) if self.depth_dir else None
            if path is None or not path.exists():
                return np.zeros((0, 2)), np.zeros((0, 3))
            d = np.load(path)
            p3, ok = lift_depth(
                kk,
                d["depth"],
                d["conf"],
                tuple(r["intrinsics"]),
                np.asarray(r["T_M_cam_cv"]).reshape(4, 4),
                cfg.fallback_depth_min_conf,
            )
        else:
            p3, ok = lift_snap(kk, index, j, cfg.fallback_snap_px)
        return kq[ok].astype(float), p3[ok].astype(float)


class Roma:
    """RoMa v2 on the GPU: matches sampled from its dense warp, in pixels."""

    def __init__(self, device: str = "cuda"):
        from romav2 import RoMaV2

        self.model = RoMaV2().to(device).eval()

    def match(
        self, image_a, image_b, n: int
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        import torch

        # RoMa v2 refuses TF32 matmuls, which the matcher turns on.
        prev = torch.get_float32_matmul_precision()
        prev_tf32 = torch.backends.cuda.matmul.allow_tf32
        torch.set_float32_matmul_precision("highest")
        torch.backends.cuda.matmul.allow_tf32 = False
        try:
            with torch.inference_mode():
                preds = self.model.match(image_a, image_b)
                m, certainty, *_ = self.model.sample(preds, n)
                ka, kb = self.model.to_pixel_coordinates(
                    m, image_a.height, image_a.width, image_b.height, image_b.width
                )
        finally:
            torch.set_float32_matmul_precision(prev)
            torch.backends.cuda.matmul.allow_tf32 = prev_tf32
        return ka.cpu().numpy(), kb.cpu().numpy(), certainty.cpu().numpy()
