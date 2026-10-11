"""Integrity and availability metrics (docs/09 §3.1, §3.6) and the
Learn-then-Test certification of the commit threshold (docs/07 §3.5).

Runs are made with the engine's commit threshold set to 0, so its
``committed`` flag only says that the error ellipse is small enough; a
threshold tau is then applied offline, which lets one run serve every tau.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy import optimize

from beliefnav_core import calibration as cal
from beliefnav_core import frames as fr
from beliefnav_core.calibration.calibrators import LOG_T_BOUNDS
from beliefnav_core.schemas import eventlog as ev
from beliefnav_core.schemas.common import Schema
from beliefnav_eval.runs import ALERT_LIMIT_M, SessionResult, Tick

# Component weights are clipped to this before taking logs.
TINY_WEIGHT = 1e-300


def committed_at(t: Tick, tau: float) -> bool:
    return t.committed and t.wmax >= tau


@dataclass
class Integrity:
    tau: float
    ticks: int
    availability: float
    misleading: float
    wrong_floor: float
    misleading_ci: tuple[float, float]


def integrity(sessions: Sequence[SessionResult], tau: float) -> Integrity:
    ticks = [t for s in sessions for t in s.ticks]
    n = len(ticks)
    committed = [t for t in ticks if committed_at(t, tau)]
    wrong = sum(not t.correct for t in committed)
    wrong_floor = sum(not t.floor_correct for t in committed)
    return Integrity(
        tau,
        n,
        len(committed) / n if n else 0.0,
        wrong / n if n else 0.0,
        wrong_floor / n if n else 0.0,
        cal.wilson_interval(wrong, n) if n else (0.0, 1.0),
    )


def session_losses(sessions: Sequence[SessionResult], tau: float) -> np.ndarray:
    """Per session: the share of its ticks that are committed and wrong."""
    return np.array(
        [
            sum(committed_at(t, tau) and not t.correct for t in s.ticks)
            / max(1, len(s.ticks))
            for s in sessions
        ]
    )


def time_to_correct_commit(s: SessionResult, tau: float) -> float | None:
    for t in s.ticks:
        if committed_at(t, tau) and t.correct:
            return t.t_s
    return None


def certify_tau(
    sessions: Sequence[SessionResult],
    taus: Sequence[float],
    alpha: float,
    delta: float,
) -> tuple[list[float], np.ndarray]:
    """Learn-then-Test: taus (tested from the most conservative down) whose
    misleading-information rate is at most alpha with probability 1 - delta.
    Losses are per-session shares in [0, 1] with Hoeffding-Bentkus p-values."""
    order = sorted(taus, reverse=True)
    losses = np.array([session_losses(sessions, tau) for tau in order])
    res = cal.learn_then_test(
        losses, alpha, delta, method="fixed_sequence", pvalue="hoeffding_bentkus"
    )
    return [order[i] for i in res.certified], res.pvalues


def floor_posterior(
    components: Sequence[tuple[int, float]], floors: Sequence[int], t: float = 1.0
) -> np.ndarray:
    """P(floor) over ``floors`` as the engine forms it under a floor
    temperature ``t`` (docs/07 §3.4d, ``FusionConfig.floor_temperature``):
    component weights raised to ``1 / t``, normalised, summed per floor."""
    w = np.array([max(x, 0.0) for _, x in components])
    logw = np.log(np.clip(w, TINY_WEIGHT, None)) / t
    tempered = np.exp(logw - logw.max())
    tempered /= tempered.sum()
    out = np.zeros(len(floors))
    index = {f: i for i, f in enumerate(floors)}
    for (f, _), x in zip(components, tempered, strict=True):
        out[index[f]] += x
    return out


def floor_samples(
    sessions: Sequence[SessionResult], floors: Sequence[int]
) -> tuple[list[list[tuple[int, float]]], np.ndarray]:
    """Ticks that have a belief: their components and the index of the true floor."""
    ticks = [t for s in sessions for t in s.ticks if t.components]
    return [t.components for t in ticks], np.array(
        [floors.index(t.true_floor) for t in ticks]
    )


def floor_nll(
    comps: Sequence[Sequence[tuple[int, float]]],
    labels: np.ndarray,
    floors: Sequence[int],
    t: float,
) -> float:
    p = np.array(
        [floor_posterior(c, floors, t)[y] for c, y in zip(comps, labels, strict=True)]
    )
    return float(-np.mean(np.log(np.clip(p, TINY_WEIGHT, 1.0))))


def fit_floor_temperature(
    comps: Sequence[Sequence[tuple[int, float]]],
    labels: np.ndarray,
    floors: Sequence[int],
) -> float:
    """The floor temperature that minimises the log loss of the true floor."""
    res = optimize.minimize_scalar(
        lambda log_t: floor_nll(comps, labels, floors, float(np.exp(log_t))),
        bounds=LOG_T_BOUNDS,
        method="bounded",
    )
    return float(np.exp(res.x))


def floor_reliability(
    comps: Sequence[Sequence[tuple[int, float]]],
    labels: np.ndarray,
    floors: Sequence[int],
    t: float,
) -> cal.ReliabilityCurve:
    """Top-label reliability of the floor posterior: its largest probability
    against whether that floor is the true one."""
    probs = np.array([floor_posterior(c, floors, t) for c in comps])
    return cal.reliability_curve(
        probs.max(axis=1), (probs.argmax(axis=1) == labels).astype(np.float64)
    )


def best_fix_baseline(
    events: Sequence[Schema], sim_truth: dict, rate_hz: float
) -> list[bool]:
    """'Trust the best fix': at each tick the latest top fix is the position.

    Returns, per tick after the first fix, whether that fix is misleading
    (wrong floor or beyond the alert limit). ``sim_truth`` maps request ids to
    (true T_{M<-C_gl}, floor) from the simulator.
    """
    t0 = events[0].t_ns
    end = events[-1].t_ns
    period = int(1e9 / rate_hz)
    tops: list[tuple[int, bool]] = []
    for e in events:
        if isinstance(e, ev.LocalizeResult) and e.response and e.response.hypotheses:
            h = e.response.hypotheses[0]
            true_cam, true_floor = sim_truth[str(e.request_id)]
            cam = fr.gl_from_cv(fr.from_row_major(h.T_M_Ccv))[:3, 3]
            err = math.hypot(cam[0] - true_cam[0, 3], cam[2] - true_cam[2, 3])
            tops.append((e.t_ns, h.floor == true_floor and err <= ALERT_LIMIT_M))
    out = []
    i = -1
    for t in range(t0, end, period):
        while i + 1 < len(tops) and tops[i + 1][0] <= t:
            i += 1
        if i >= 0:
            out.append(not tops[i][1])
    return out


def fix_nees(events: Sequence[Schema], sim) -> list[float]:
    """NEES of correct fixes in (x, y, z, yaw) against the true camera pose,
    with the server's reported covariance (docs/07 §9)."""
    out = []
    for e in events:
        if not (isinstance(e, ev.LocalizeResult) and e.response):
            continue
        labels = sim.fix_labels[str(e.request_id)]
        true_cam, _ = sim.fix_truth[str(e.request_id)]
        for h, ok in zip(e.response.hypotheses, labels, strict=True):
            if not ok:
                continue
            cam = fr.gl_from_cv(fr.from_row_major(h.T_M_Ccv))
            err = np.array(
                [
                    *(cam[:3, 3] - true_cam[:3, 3]),
                    fr.wrap_angle(fr.yaw_of(cam[:3, :3]) - fr.yaw_of(true_cam[:3, :3])),
                ]
            )
            c6 = np.array(h.cov6).reshape(6, 6)
            idx = [0, 1, 2, 4]
            r = c6[np.ix_(idx, idx)]
            out.append(float(err @ np.linalg.solve(r, err)))
    return out
