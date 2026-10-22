"""The learned parts of localization on the GPU: ALIKED local features,
MegaLoc global descriptors (the mapping pipeline's own extractors, so query
and map features agree) and LightGlue matching."""

from __future__ import annotations

from typing import Protocol

import numpy as np
from PIL import Image

from beliefnav_core.config import FeatureConfig, LocalizationConfig


class Models(Protocol):
    def describe(self, image: Image.Image, turns: int) -> np.ndarray: ...

    def local(self, rgb: np.ndarray, turns: int) -> dict: ...

    def match(self, query: dict, keyframes: list[dict]) -> list[np.ndarray]: ...


class GpuModels:
    def __init__(
        self,
        cfg: FeatureConfig | None = None,
        loc: LocalizationConfig | None = None,
        device: str | None = None,
    ):
        import torch
        from lightglue import LightGlue

        from beliefnav_map import features

        self.cfg = cfg or FeatureConfig()
        loc = loc or LocalizationConfig()
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        if self.device == "cuda":
            torch.backends.cudnn.benchmark = True
            torch.backends.cuda.matmul.allow_tf32 = True
            torch.backends.cudnn.allow_tf32 = True
        self._features = features
        self.aliked = features.load_local_model(self.cfg, self.device)
        self.megaloc, self.tf = features.load_global_model(self.cfg, self.device)
        self.matcher = LightGlue(features="aliked").eval().to(self.device)
        if loc.compile_matcher and self.device == "cuda":
            self.matcher.compile(
                mode="reduce-overhead", static_lengths=list(loc.matcher_static_lengths)
            )

    def warm_up(self) -> None:
        """Run every compiled length once, so no request pays for compiling."""
        rng = np.random.default_rng(0)
        rgb = (rng.random((360, 640, 3)) * 255).astype(np.uint8)
        self.describe(Image.fromarray(rgb), 0)
        q = self.local(rgb, 0)
        for n in (256, 768, 1280, 1800):
            k = {
                "keypoints": (rng.random((n, 2)) * [640, 360]).astype(np.float32),
                "descriptors": rng.standard_normal((n, 128)).astype(np.float32),
                "image_size": np.array([640, 360]),
            }
            self.match(q, [k])

    def describe(self, image: Image.Image, turns: int) -> np.ndarray:
        return self._features.global_descriptors(
            self.megaloc, self.tf, [image], [turns], self.device
        )[0]

    def local(self, rgb: np.ndarray, turns: int) -> dict:
        return self._features.local_features(
            self.aliked, rgb, turns, self.cfg, self.device
        )

    def match(self, query: dict, keyframes: list[dict]) -> list[np.ndarray]:
        """Index pairs (query keypoint, keyframe keypoint) per keyframe."""
        import torch

        def feats(f: dict) -> dict:
            return {
                "keypoints": torch.from_numpy(f["keypoints"])
                .float()[None]
                .to(self.device),
                "descriptors": torch.from_numpy(np.ascontiguousarray(f["descriptors"]))
                .float()[None]
                .to(self.device),
                "image_size": torch.from_numpy(np.asarray(f["image_size"]))
                .float()[None]
                .to(self.device),
            }

        q = feats(query)
        out = []
        with torch.inference_mode():
            for k in keyframes:
                m = self.matcher({"image0": q, "image1": feats(k)})
                out.append(m["matches"][0].cpu().numpy())
        return out
