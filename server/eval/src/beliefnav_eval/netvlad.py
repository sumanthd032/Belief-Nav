"""NetVLAD (VGG16, Pitts30K, whitened to 4096-d) for the B-classic baseline
of docs/09 §3.2. Evaluation only; never part of the served pipeline.

Adapted from hloc's ``hloc/extractors/netvlad.py`` (Apache-2.0,
github.com/cvg/Hierarchical-Localization), which reads the authors' MATLAB
weights (``Pitts30K_struct.mat``, from cvg-data.inf.ethz.ch/hloc/netvlad).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np


def build(path: Path, device: str):
    """The model with the MATLAB weights loaded, and its preprocessing."""
    import torch
    import torch.nn.functional as F
    from scipy.io import loadmat
    from torch import nn
    from torchvision import models

    class NetVLADLayer(nn.Module):
        def __init__(self, input_dim: int = 512, k: int = 64):
            super().__init__()
            self.score_proj = nn.Conv1d(input_dim, k, kernel_size=1, bias=False)
            self.centers = nn.Parameter(torch.empty([input_dim, k]))
            self.output_dim = input_dim * k

        def forward(self, x):
            b = x.size(0)
            scores = F.softmax(self.score_proj(x), dim=1)
            diff = x.unsqueeze(2) - self.centers.unsqueeze(0).unsqueeze(-1)
            desc = (scores.unsqueeze(1) * diff).sum(dim=-1)
            desc = F.normalize(desc, dim=1)  # intra-normalisation
            return F.normalize(desc.view(b, -1), dim=1)

    class NetVLAD(nn.Module):
        def __init__(self):
            super().__init__()
            vgg = next(iter(models.vgg16().children()))
            # Without the last ReLU and max pooling.
            self.backbone = nn.Sequential(*list(vgg.children())[:-2])
            self.netvlad = NetVLADLayer()
            self.whiten = nn.Linear(self.netvlad.output_dim, 4096)

        def forward(self, x):  # x: B x 3 x H x W, 0..255 minus the mean image
            d = self.backbone(x)
            b, c = d.shape[:2]
            d = F.normalize(d.view(b, c, -1), dim=1)
            return F.normalize(self.whiten(self.netvlad(d)), dim=1)

    model = NetVLAD()
    mat = loadmat(str(path), struct_as_record=False, squeeze_me=True)
    layers = mat["net"].layers
    for layer, ml in zip(model.backbone.children(), layers, strict=False):
        if isinstance(layer, nn.Conv2d):
            layer.weight = nn.Parameter(
                torch.tensor(ml.weights[0]).float().permute([3, 2, 0, 1])
            )
            layer.bias = nn.Parameter(torch.tensor(ml.weights[1]).float())
    score_w = layers[30].weights[0]  # D x K
    center_w = -layers[30].weights[1]  # stored negated in the MATLAB code
    model.netvlad.score_proj.weight = nn.Parameter(
        torch.tensor(score_w).float().permute([1, 0]).unsqueeze(-1)
    )
    model.netvlad.centers = nn.Parameter(torch.tensor(center_w).float())
    w = layers[33].weights[0]
    model.whiten.weight = nn.Parameter(
        torch.tensor(w).float().squeeze().permute([1, 0])
    )
    model.whiten.bias = nn.Parameter(
        torch.tensor(layers[33].weights[1].squeeze()).float()
    )
    mean = np.asarray(mat["net"].meta.normalization.averageImage[0, 0], np.float32)
    return model.eval().to(device), mean


class NetVLADDescriber:
    """Unit 4096-d descriptors of PIL images, longer side resized to
    ``resize_max`` (hloc's setting for NetVLAD)."""

    def __init__(self, path: Path, device: str = "cuda", resize_max: int = 1024):
        self.model, self.mean = build(path, device)
        self.device, self.resize_max = device, resize_max

    def __call__(self, image) -> np.ndarray:
        import torch

        s = self.resize_max / max(image.size)
        if s < 1:
            image = image.resize((round(image.width * s), round(image.height * s)))
        x = np.asarray(image.convert("RGB"), np.float32) - self.mean
        t = torch.from_numpy(x).permute(2, 0, 1)[None].to(self.device)
        with torch.inference_mode():
            return self.model(t)[0].float().cpu().numpy()
