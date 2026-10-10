"""Calibration and consistency metrics: ECE, reliability curves, Brier score,
log loss and NEES (docs/07 §9, docs/09)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import stats

Array = NDArray[np.float64]

DEFAULT_ECE_BINS = 15


@dataclass(frozen=True)
class ReliabilityCurve:
    """Per bin: mean predicted probability, observed frequency and count."""

    edges: Array
    confidence: Array
    frequency: Array
    count: NDArray[np.int64]

    @property
    def ece(self) -> float:
        n = self.count.sum()
        used = self.count > 0
        gap = np.abs(self.confidence[used] - self.frequency[used])
        return float(np.sum(self.count[used] * gap) / n)


def reliability_curve(
    p: ArrayLike,
    y: ArrayLike,
    n_bins: int = DEFAULT_ECE_BINS,
    strategy: Literal["uniform", "quantile"] = "uniform",
) -> ReliabilityCurve:
    """Bin predictions of the positive class and compare with outcomes."""
    ps = np.asarray(p, dtype=np.float64)
    ys = np.asarray(y, dtype=np.float64)
    if strategy == "uniform":
        edges = np.linspace(0.0, 1.0, n_bins + 1)
    else:
        edges = np.unique(np.quantile(ps, np.linspace(0.0, 1.0, n_bins + 1)))
        edges[0], edges[-1] = 0.0, 1.0
    # Bin i holds edges[i] <= p < edges[i+1]; p = 1 falls in the last bin.
    idx = np.clip(np.searchsorted(edges, ps, side="right") - 1, 0, len(edges) - 2)
    k = len(edges) - 1
    count = np.bincount(idx, minlength=k)
    with np.errstate(invalid="ignore", divide="ignore"):
        conf = np.bincount(idx, weights=ps, minlength=k) / count
        freq = np.bincount(idx, weights=ys, minlength=k) / count
    return ReliabilityCurve(edges, conf, freq, count.astype(np.int64))


def ece(
    p: ArrayLike,
    y: ArrayLike,
    n_bins: int = DEFAULT_ECE_BINS,
    strategy: Literal["uniform", "quantile"] = "uniform",
) -> float:
    """Expected calibration error of binary predictions."""
    return reliability_curve(p, y, n_bins, strategy).ece


def top_label_ece(
    probs: ArrayLike, labels: ArrayLike, n_bins: int = DEFAULT_ECE_BINS
) -> float:
    """ECE of the most likely class (for example the floor posterior)."""
    pm = np.asarray(probs, dtype=np.float64)
    conf = pm.max(axis=1)
    correct = (pm.argmax(axis=1) == np.asarray(labels)).astype(np.float64)
    return ece(conf, correct, n_bins)


def brier(p: ArrayLike, y: ArrayLike) -> float:
    return float(np.mean((np.asarray(p, dtype=np.float64) - np.asarray(y)) ** 2))


def log_loss(p: ArrayLike, y: ArrayLike, eps: float = 1e-12) -> float:
    ps = np.clip(np.asarray(p, dtype=np.float64), eps, 1.0 - eps)
    ys = np.asarray(y, dtype=np.float64)
    return float(-np.mean(ys * np.log(ps) + (1.0 - ys) * np.log(1.0 - ps)))


def nees(errors: ArrayLike, covariances: ArrayLike) -> Array:
    """Normalised estimation error squared, ``e^T P^-1 e``, per sample."""
    e = np.asarray(errors, dtype=np.float64)
    cov = np.asarray(covariances, dtype=np.float64)
    return np.einsum("ni,ni->n", e, np.linalg.solve(cov, e[..., None])[..., 0])


@dataclass(frozen=True)
class NeesCheck:
    mean: float
    lower: float
    upper: float

    @property
    def consistent(self) -> bool:
        return self.lower <= self.mean <= self.upper


def nees_consistency(
    values: ArrayLike, dof: int, confidence: float = 0.95
) -> NeesCheck:
    """Two-sided chi-square test of the mean NEES of a consistent estimator."""
    v = np.asarray(values, dtype=np.float64)
    n = len(v)
    a = (1.0 - confidence) / 2.0
    lo = stats.chi2.ppf(a, n * dof) / n
    hi = stats.chi2.ppf(1.0 - a, n * dof) / n
    return NeesCheck(float(v.mean()), float(lo), float(hi))


def covariance_inflation(values: ArrayLike, dof: int) -> float:
    """Scalar k such that covariances k * P give a mean NEES equal to dof.

    This fits the PnP covariance inflation of docs/07 §2.2 and §9.
    """
    return float(np.mean(np.asarray(values, dtype=np.float64)) / dof)
