"""Replayable need searches in the synthetic need world (Step 3).

For each generated need this draws what the service cannot know: the
person's belief (sometimes split across look-alike floors), the true start,
and the verifier's answer at every candidate, drawn once so that every
setting replays the same world (common random numbers).
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

import numpy as np

from beliefnav_core.config import NeedConfig
from beliefnav_core.config.base import Config
from beliefnav_need.certify import ReplayItem
from beliefnav_need.distances import Distances
from beliefnav_need.fit import labels
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.search import build_problem
from beliefnav_need.verify import VerifierCalibration
from beliefnav_sim.need_world import Need, NeedWorld


class NeedSessionConfig(Config):
    # The verifier's p_yes is Beta(a, b) when the place satisfies the need and
    # Beta(b, a) when it does not.
    verifier_beta_a: float = 5.0
    verifier_beta_b: float = 1.5
    labelled_frames: int = 400
    # Share of needs asked while the floor is still uncertain, and the weight
    # range of the true floor in that case.
    ambiguous_share: float = 0.3
    true_weight_min: float = 0.5
    true_weight_max: float = 0.9


def _rng(seed: int, key: str) -> np.random.Generator:
    h = int(hashlib.sha256(f"{seed}/{key}".encode()).hexdigest()[:8], 16)
    return np.random.default_rng(h)


def belief_of(
    need: Need, world: NeedWorld, cfg: NeedSessionConfig, seed: int
) -> list[tuple[str, float]]:
    rng = _rng(seed, "belief/" + need.need_id)
    if rng.random() >= cfg.ambiguous_share:
        return [(need.start_node, 1.0)]
    floors = sorted({n.floor for n in world.nav.nodes} - {need.start_floor})
    other = floors[int(rng.integers(len(floors)))]
    twin = need.start_node.replace(f"F{need.start_floor}-", f"F{other}-", 1)
    w = float(rng.uniform(cfg.true_weight_min, cfg.true_weight_max))
    return [(need.start_node, w), (twin, 1.0 - w)]


def verifier_draws(
    satisfies: np.ndarray, cfg: NeedSessionConfig, rng: np.random.Generator
) -> np.ndarray:
    a, b = cfg.verifier_beta_a, cfg.verifier_beta_b
    return np.where(
        satisfies, rng.beta(a, b, satisfies.size), rng.beta(b, a, satisfies.size)
    )


def verifier_calibrations(
    taus: Sequence[float], cfg: NeedSessionConfig, seed: int
) -> dict[float, VerifierCalibration]:
    """Confusion matrices measured on simulated labelled frames."""
    rng = _rng(seed, "frames")
    sat = np.arange(2 * cfg.labelled_frames) < cfg.labelled_frames
    p_yes = verifier_draws(sat, cfg, rng)
    return {t: VerifierCalibration.fit(p_yes, sat, t) for t in taus}


def replay_items(
    world: NeedWorld,
    pipe: NeedPipeline,
    needs: Sequence[Need],
    dist: Distances,
    need_cfg: NeedConfig,
    cfg: NeedSessionConfig,
    seed: int,
) -> list[ReplayItem]:
    help_nav = world.places[world.help_desk].node.nav_node
    out = []
    for n in needs:
        sc = pipe.score(n.text, n.time_local)
        starts = belief_of(n, world, cfg, seed)
        prob = build_problem(pipe, sc, dist, starts, help_nav, need_cfg)
        sat = labels(pipe, sc.raw, n.satisfying)
        navs = [p.nav_node for p in prob.places]
        true_d0 = dist.matrix([n.start_node], navs)[0]
        true_fail0 = dist.between(n.start_node, help_nav) + need_cfg.fallback_penalty_m
        draws = verifier_draws(sat, cfg, _rng(seed, "verify/" + n.need_id))
        out.append(
            ReplayItem(prob, sat, true_d0, true_fail0, draws, bool(n.satisfying))
        )
    return out
