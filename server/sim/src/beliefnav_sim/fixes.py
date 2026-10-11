"""Simulated relocalization server (docs/06 §3.2, docs/07 §3.2).

For a query from a known true camera pose it returns what a real server
plausibly would on look-alike floors:
- the correct fix, with probability equal to the view's localizability;
- confusers: look-alike views (the same place on another floor, or the
  half-turn twin on any floor), each more likely the more its view
  resembles the true one, within a budget of expected confusers per query,
  with features that overlap those of correct fixes;
- occasional gross outliers, some of them tilted (the gravity gate's job).
``p_correct`` comes from a logistic calibrator fitted on simulated training
fixes, as the real server will fit one on held-out mapping frames.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cache
from uuid import UUID

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.calibration import LogisticCalibrator
from beliefnav_core.config import Config, LocalizationConfig
from beliefnav_core.schemas import api
from beliefnav_sim.world import World


class FixModelConfig(Config):
    """Error and confusion model of the simulated server. Pessimistic defaults."""

    pos_sd_m: float = 0.15
    rot_sd_deg: float = 1.5
    # The server under-reports its uncertainty by this factor (sd), so the
    # phone needs a calibrated covariance inflation (docs/07 §9).
    reported_sd_scale: float = 0.7
    success_scale: float = 1.0
    confuser_rate: float = 0.7
    confuser_alias_power: float = 4.0
    # Expected look-alike weight per query above which confusers are thinned,
    # so a place with many look-alikes does not return all of them.
    confuser_budget: float = 1.5
    outlier_prob: float = 0.05
    tilted_outlier_share: float = 0.5
    tilted_outlier_min_deg: float = 5.0
    tilted_outlier_max_deg: float = 20.0
    latency_median_s: float = 0.35
    latency_log_sd: float = 0.4
    calibrator_samples: int = 20_000
    seed: int = 20261011


CORRECT, CONFUSER, OUTLIER = 0, 1, 2


def features(kind: int, loc: float, rng: np.random.Generator) -> np.ndarray:
    """(inliers, inlier_ratio, retrieval_sim, alias_margin, reproj_px)."""
    if kind == CORRECT:
        inl = rng.lognormal(math.log(30 + 220 * loc), 0.35)
        ratio = rng.normal(0.35 + 0.3 * loc, 0.08)
        sim, margin, reproj = (
            rng.normal(0.78, 0.05),
            rng.normal(0.03, 0.04),
            rng.normal(1.5, 0.4),
        )
    elif kind == CONFUSER:
        inl = rng.lognormal(math.log(25 + 180 * loc), 0.4)
        ratio = rng.normal(0.3 + 0.25 * loc, 0.1)
        sim, margin, reproj = (
            rng.normal(0.76, 0.05),
            rng.normal(-0.01, 0.04),
            rng.normal(1.9, 0.5),
        )
    else:
        inl = rng.lognormal(math.log(20), 0.4)
        ratio = rng.normal(0.15, 0.06)
        sim, margin, reproj = (
            rng.normal(0.6, 0.08),
            rng.normal(0.0, 0.06),
            rng.normal(3.0, 0.8),
        )
    return np.array(
        [
            max(12.0, round(inl)),
            float(np.clip(ratio, 0.02, 0.98)),
            float(np.clip(sim, 0.0, 1.0)),
            float(np.clip(margin, -1.0, 1.0)),
            max(0.3, float(reproj)),
        ]
    )


def _design(phi: np.ndarray) -> np.ndarray:
    x = np.atleast_2d(phi).copy()
    x[:, 0] = np.log(x[:, 0])
    return x


@cache
def calibrator(cfg: FixModelConfig) -> LogisticCalibrator:
    """``p_correct`` model fitted on simulated training fixes."""
    rng = np.random.default_rng([cfg.seed, 99])
    kinds = rng.choice(
        [CORRECT, CONFUSER, OUTLIER], size=cfg.calibrator_samples, p=[0.5, 0.35, 0.15]
    )
    locs = rng.uniform(0.2, 0.95, size=cfg.calibrator_samples)
    phi = np.array([features(k, loc, rng) for k, loc in zip(kinds, locs, strict=True)])
    return LogisticCalibrator.fit(_design(phi), (kinds == CORRECT).astype(float))


def p_correct(cfg: FixModelConfig, phi: np.ndarray) -> float:
    return float(calibrator(cfg).predict(_design(phi))[0])


def _small_rotation(rng: np.random.Generator, sd_rad: float) -> np.ndarray:
    v = rng.normal(0.0, sd_rad, 3)
    angle = float(np.linalg.norm(v))
    if angle == 0.0:
        return np.eye(3)
    axis = v / angle
    q = [*(axis * math.sin(angle / 2)), math.cos(angle / 2)]
    return fr.rotation_from_quaternion(q)


@dataclass
class Fix:
    """One returned hypothesis and the truth the phone never sees."""

    hypothesis: api.LocalizeHypothesis
    kind: int
    correct: bool


def uuid_from(rng: np.random.Generator) -> UUID:
    return UUID(bytes=rng.bytes(16), version=4)


def localize(
    world: World,
    cfg: FixModelConfig,
    true_m_cgl: np.ndarray,
    floor: int,
    rng: np.random.Generator,
    high_res: bool = False,
) -> tuple[list[Fix], float]:
    """Hypotheses for a query from ``true_m_cgl`` (T_{M<-C_gl}) on ``floor``,
    best first, and the simulated server latency in seconds."""
    loc_cfg = LocalizationConfig()
    pos = true_m_cgl[:3, 3]
    heading = fr.view_heading(true_m_cgl[:3, :3])
    view = world.view(pos, floor, heading)
    pos_sd = cfg.pos_sd_m * (0.7 if high_res else 1.0)
    rot_sd = math.radians(cfg.rot_sd_deg)
    candidates: list[tuple[np.ndarray, int, int, float]] = []
    if rng.random() < min(1.0, cfg.success_scale * view.localizability):
        candidates.append((true_m_cgl, floor, CORRECT, view.localizability))
    own = world.descriptor(view)
    images = []
    for img, g in world.lookalike_images(true_m_cgl, floor):
        other = world.view(img[:3, 3], g, fr.view_heading(img[:3, :3]))
        sim = max(0.0, float(own @ world.descriptor(other)))
        images.append((img, g, other, sim**cfg.confuser_alias_power))
    total = sum(w for *_, w in images)
    thin = min(1.0, cfg.confuser_budget / total) if total > 0.0 else 1.0
    for img, g, other, w in images:
        if rng.random() < cfg.confuser_rate * w * thin:
            candidates.append((img, g, CONFUSER, other.localizability))
    if rng.random() < cfg.outlier_prob:
        node = world.place_nodes[rng.integers(len(world.place_nodes))]
        r = fr.rot_y(rng.uniform(-math.pi, math.pi)) @ true_m_cgl[:3, :3]
        if rng.random() < cfg.tilted_outlier_share:
            tilt = math.radians(
                rng.uniform(cfg.tilted_outlier_min_deg, cfg.tilted_outlier_max_deg)
            )
            r = fr.rot_x(tilt) @ r
        p = np.asarray(node.xyz) + np.array([0.0, world.spec.eye_height_m, 0.0])
        candidates.append((fr.se3(r, p), node.floor, OUTLIER, 0.3))
    fixes = []
    for pose, f, kind, loc in candidates:
        noisy = fr.se3(
            _small_rotation(rng, rot_sd) @ pose[:3, :3],
            pose[:3, 3] + rng.normal(0.0, pos_sd, 3),
        )
        phi = features(kind, loc, rng)
        p = p_correct(cfg, phi)
        if p < loc_cfg.min_p_correct:
            continue
        rep_pos = (pos_sd * cfg.reported_sd_scale) ** 2
        rep_rot = (rot_sd * cfg.reported_sd_scale) ** 2
        cov6 = np.diag([rep_pos] * 3 + [rep_rot] * 3)
        place = world.nearest_place(noisy[:3, 3], f)
        hyp = api.LocalizeHypothesis(
            T_M_Ccv=fr.to_row_major(fr.cv_from_gl(noisy)),
            cov6=[float(v) for v in cov6.reshape(36)],
            floor=f,
            place_node=place.id,
            inliers=int(phi[0]),
            inlier_ratio=round(float(phi[1]), 4),
            retrieval_sim=round(float(phi[2]), 4),
            alias_margin=round(float(phi[3]), 4),
            reproj_px=round(float(phi[4]), 3),
            p_correct=round(p, 6),
        )
        fixes.append(Fix(hyp, kind, kind == CORRECT))
    fixes.sort(key=lambda fx: -fx.hypothesis.p_correct)
    latency = float(rng.lognormal(math.log(cfg.latency_median_s), cfg.latency_log_sd))
    return fixes[: loc_cfg.max_hypotheses], latency
