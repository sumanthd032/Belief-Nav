"""Probability calibrators (docs/07 §9): logistic, isotonic, temperature.

Each calibrator is fitted offline on held-out data and stored as a small JSON
document (``to_dict``) next to the map version it was fitted on. The server
applies them (``p_correct``, need scores). The phone receives calibrated
``p_correct`` and applies the floor temperature of ``FusionConfig``; applying
a stored floor-posterior calibrator in Kotlin, checked on shared fixtures as
the frame math is, comes with the field-data fit in Step 11 (S11.4, D-0076).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import optimize
from scipy.special import expit, log_softmax, logit, softmax

Array = NDArray[np.float64]

# Probabilities are clipped to [EPS, 1 - EPS] before taking logits.
EPS = 1e-12
# Search range of the temperature, on a log scale.
LOG_T_BOUNDS = (np.log(0.02), np.log(50.0))


def _as_2d(x: ArrayLike) -> Array:
    a = np.asarray(x, dtype=np.float64)
    return a[:, None] if a.ndim == 1 else a


def _labels(y: ArrayLike) -> Array:
    a = np.asarray(y, dtype=np.float64)
    if not np.all((a == 0.0) | (a == 1.0)):
        raise ValueError("binary labels must be 0 or 1")
    return a


@dataclass(frozen=True)
class LogisticCalibrator:
    """``P(y = 1 | x) = sigmoid(w . z + b)`` on standardised features ``z``.

    With one feature (a raw score or its logit) this is Platt scaling; with
    several it is the fix-correctness model of docs/07 §3.2 and the need-score
    fusion of §5.2.
    """

    mean: tuple[float, ...]
    scale: tuple[float, ...]
    coef: tuple[float, ...]
    intercept: float

    @classmethod
    def fit(cls, x: ArrayLike, y: ArrayLike, l2: float = 1e-4) -> LogisticCalibrator:
        xs = _as_2d(x)
        ys = _labels(y)
        mean = xs.mean(axis=0)
        scale = xs.std(axis=0)
        scale[scale == 0.0] = 1.0
        z = (xs - mean) / scale
        n, d = z.shape

        def loss(params: Array) -> tuple[float, Array]:
            w, b = params[:d], params[d]
            s = z @ w + b
            nll = np.mean(np.logaddexp(0.0, s) - ys * s) + 0.5 * l2 * (w @ w)
            r = expit(s) - ys
            grad = np.concatenate([z.T @ r / n + l2 * w, [r.mean()]])
            return nll, grad

        res = optimize.minimize(loss, np.zeros(d + 1), jac=True, method="L-BFGS-B")
        if not res.success:
            raise RuntimeError(f"logistic fit did not converge: {res.message}")
        return cls(tuple(mean), tuple(scale), tuple(res.x[:d]), float(res.x[d]))

    def predict(self, x: ArrayLike) -> Array:
        z = (_as_2d(x) - np.asarray(self.mean)) / np.asarray(self.scale)
        return expit(z @ np.asarray(self.coef) + self.intercept)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": "logistic",
            "mean": list(self.mean),
            "scale": list(self.scale),
            "coef": list(self.coef),
            "intercept": self.intercept,
        }


@dataclass(frozen=True)
class IsotonicCalibrator:
    """Monotone map from a score to a probability, linear between knots."""

    x: tuple[float, ...]
    y: tuple[float, ...]

    @classmethod
    def fit(cls, scores: ArrayLike, y: ArrayLike) -> IsotonicCalibrator:
        s = np.asarray(scores, dtype=np.float64)
        ys = _labels(y)
        # Pool equal scores first so ties get one value.
        knots, inverse, counts = np.unique(s, return_inverse=True, return_counts=True)
        means = np.bincount(inverse, weights=ys) / counts
        fitted = optimize.isotonic_regression(means, weights=counts, increasing=True).x
        return cls(tuple(knots), tuple(np.clip(fitted, 0.0, 1.0)))

    def predict(self, scores: ArrayLike) -> Array:
        return np.interp(np.asarray(scores, dtype=np.float64), self.x, self.y)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "isotonic", "x": list(self.x), "y": list(self.y)}


@dataclass(frozen=True)
class TemperatureScaling:
    """Divide logits by a fitted temperature ``t`` (> 1 softens).

    Binary input is a probability of the positive class; multiclass input is a
    matrix of logits (for example log weights of belief components).
    """

    t: float

    @staticmethod
    def _binary_logits(p: ArrayLike) -> Array:
        return logit(np.clip(np.asarray(p, dtype=np.float64), EPS, 1.0 - EPS))

    @classmethod
    def fit_binary(cls, p: ArrayLike, y: ArrayLike) -> TemperatureScaling:
        z = cls._binary_logits(p)
        ys = _labels(y)

        def nll(log_t: float) -> float:
            s = z / np.exp(log_t)
            return float(np.mean(np.logaddexp(0.0, s) - ys * s))

        res = optimize.minimize_scalar(nll, bounds=LOG_T_BOUNDS, method="bounded")
        return cls(float(np.exp(res.x)))

    @classmethod
    def fit_multiclass(cls, logits: ArrayLike, labels: ArrayLike) -> TemperatureScaling:
        z = np.asarray(logits, dtype=np.float64)
        idx = np.asarray(labels, dtype=np.int64)

        def nll(log_t: float) -> float:
            lp = log_softmax(z / np.exp(log_t), axis=1)
            return float(-np.mean(lp[np.arange(len(idx)), idx]))

        res = optimize.minimize_scalar(nll, bounds=LOG_T_BOUNDS, method="bounded")
        return cls(float(np.exp(res.x)))

    def predict_binary(self, p: ArrayLike) -> Array:
        return expit(self._binary_logits(p) / self.t)

    def predict_multiclass(self, logits: ArrayLike) -> Array:
        return softmax(np.asarray(logits, dtype=np.float64) / self.t, axis=1)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "temperature", "t": self.t}


def calibrator_from_dict(d: dict[str, Any]):
    match d["kind"]:
        case "logistic":
            return LogisticCalibrator(
                tuple(d["mean"]),
                tuple(d["scale"]),
                tuple(d["coef"]),
                float(d["intercept"]),
            )
        case "isotonic":
            return IsotonicCalibrator(tuple(d["x"]), tuple(d["y"]))
        case "temperature":
            return TemperatureScaling(float(d["t"]))
    raise ValueError(f"unknown calibrator kind {d['kind']!r}")
