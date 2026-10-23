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
            # No cuDNN autotuning: part of ALIKED runs on shapes set by the
            # keypoint count, so every new photo would be tuned again (about
            # 80 ms, E-09-02).
            torch.backends.cudnn.benchmark = False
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
        """Index pairs (query keypoint, keyframe keypoint) per keyframe, all
        keyframes in one batched LightGlue call (S9.1, E-09-02)."""
        import torch

        if not keyframes:
            return []
        n = max(len(k["keypoints"]) for k in keyframes)
        m = len(query["keypoints"])
        with (
            torch.inference_mode(),
            _per_item_padding(
                self.matcher,
                [m] * len(keyframes),
                [len(k["keypoints"]) for k in keyframes],
            ),
        ):
            r = self.matcher(
                {
                    "image0": _stack([query] * len(keyframes), m, self.device),
                    "image1": _stack(keyframes, n, self.device),
                }
            )
        out = []
        for x, k in zip(r["matches"], keyframes, strict=True):
            x = x.cpu().numpy()
            out.append(x[x[:, 1] < len(k["keypoints"])])  # never padding
        return out


def _stack(fs: list[dict], n: int, device: str) -> dict:
    """Features of several images padded to ``n`` keypoints, filled in one
    numpy array per field and sent to the device once (S9.1: per-item
    tensors cost about 15 ms a call)."""
    import torch

    b = len(fs)
    d = fs[0]["descriptors"].shape[1]
    kp = np.zeros((b, n, 2), np.float32)
    desc = np.zeros((b, n, d), np.float16)
    size = np.zeros((b, 2), np.float32)
    for i, f in enumerate(fs):
        k = len(f["keypoints"])
        kp[i, :k] = f["keypoints"]
        desc[i, :k] = f["descriptors"]
        size[i] = f["image_size"]
    return {
        "keypoints": torch.from_numpy(kp).to(device),
        "descriptors": torch.from_numpy(desc).to(device).float(),
        "image_size": torch.from_numpy(size).to(device),
    }


class _per_item_padding:
    """Run LightGlue's padded path with one mask per batch item.

    LightGlue pads a batch to a static length and masks the padding, but
    with one length for the whole batch and a mask that does not broadcast
    over attention heads. While active, its ``pad_to_length`` (called for
    desc0, desc1, kpts0 and kpts1, in that order) masks each item at its own
    length, with a head axis."""

    _lock = __import__("threading").Lock()

    def __init__(self, matcher, lens0: list[int], lens1: list[int]):
        self.matcher = matcher
        self.lens = (lens0, lens1)
        self.calls = 0

    def _pad(self, x, length):
        import torch

        lens = self.lens[self.calls % 2]
        self.calls += 1
        y = torch.zeros(
            *x.shape[:-2], length, x.shape[-1], device=x.device, dtype=x.dtype
        )
        y[..., : x.shape[-2], :] = x
        mask = torch.zeros(x.shape[0], 1, length, 1, dtype=torch.bool, device=x.device)
        for b, n in enumerate(lens):
            mask[b, :, :n] = True
        return y, mask

    def __enter__(self):
        import lightglue.lightglue as lg

        self._lock.acquire()
        self._orig = lg.pad_to_length
        self._static = self.matcher.static_lengths
        lg.pad_to_length = self._pad
        self.matcher.static_lengths = [max(max(self.lens[0]), max(self.lens[1]))]
        return self

    def __exit__(self, *exc):
        import lightglue.lightglue as lg

        lg.pad_to_length = self._orig
        self.matcher.static_lengths = self._static
        self._lock.release()
        return False
