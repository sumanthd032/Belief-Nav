"""Gated pair selection (S7.3, P2.2; docs/08 §4.3).

Candidate pairs are the union of:
1. sequential: within ``sequential_window`` keyframes in the same session;
2. prior-spatial: same ARCore frame (one session, split at tracking losses),
   camera centres within 6 m, viewing directions within 60 degrees and
   heights within 1.5 m (different frames are unrelated, so the prior says
   nothing across them);
3. retrieval: each keyframe's top-15 by global descriptor, kept only if both
   frames carry the same operator floor label, neither is on a stair climb,
   and, within one ARCore frame, the prior puts them less than 30 m apart.
4. cross-frame retrieval: each keyframe's top-10 among the keyframes of
   other ARCore frames (other sessions, or other segments of its own
   session) that rule 3's gate allows.

Rule 3's floor gate is what keeps two identical-looking corridors on
different floors from ever being matched. A stair bridge joins the floors
through its own continuous track: its floor 5 end matches floor 5, its
floor 6 end matches floor 6, and its climb (Stairs start to Stairs end)
matches nothing outside the bridge, because staircases look alike; two
bridges are never matched with each other (D-0120).
The stage counts the pairs that break the gate, which must be zero.

Keyframes without a pose (a plain video, D-0098) get only rules 1 and 3,
without the distance limit of rule 3.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from beliefnav_core.config import PairConfig
from beliefnav_map.keyframes import Keyframe

SEQUENTIAL, PRIOR, RETRIEVAL, CROSS = "sequential", "prior", "retrieval", "cross"


def _centres_and_views(kfs: list[Keyframe]) -> tuple[np.ndarray, np.ndarray]:
    """NaN rows for keyframes without a pose (a plain video)."""
    t = np.array(
        [
            np.asarray(k.T_A_Cgl).reshape(4, 4)
            if k.T_A_Cgl is not None
            else np.full((4, 4), np.nan)
            for k in kfs
        ]
    )
    # C_gl looks down its -z axis.
    return t[:, :3, 3], -t[:, :3, 2]


def floor_ok(
    a: Keyframe, b: Keyframe, climbing: set[str], bridges: frozenset[str] = frozenset()
) -> bool:
    if a.id in climbing or b.id in climbing:
        return False
    # Bridges are different staircases: they join the floors' own walks,
    # never each other (D-0120).
    if a.session != b.session and a.session in bridges and b.session in bridges:
        return False
    return a.floor is not None and a.floor == b.floor


def climbing_keyframes(kfs: list[Keyframe], sessions) -> set[str]:
    """Ids of keyframes taken between a Stairs start tap and the next Stairs
    end tap of a stair-bridge session."""
    from beliefnav_core.schemas import capture

    spans: dict[str, list[tuple[int, int]]] = {}
    for s in sessions:
        if s.meta.kind != capture.SessionKind.STAIR_BRIDGE:
            continue
        start = None
        for a in sorted(s.annotations, key=lambda a: a.t_ns):
            if a.kind == capture.AnnotationKind.STAIRS_START:
                start = a.t_ns
            elif a.kind == capture.AnnotationKind.STAIRS_END and start is not None:
                spans.setdefault(s.meta.session_id, []).append((start, a.t_ns))
                start = None
    return {
        k.id
        for k in kfs
        if any(t0 <= k.t_ns <= t1 for t0, t1 in spans.get(k.session, ()))
    }


def select(
    kfs: list[Keyframe],
    desc: np.ndarray | None,
    climbing: set[str],
    cfg: PairConfig,
    bridges: frozenset[str] = frozenset(),
) -> tuple[dict[tuple[int, int], str], dict]:
    """Pairs as index tuples (i < j) with the rule that first proposed them."""
    n = len(kfs)
    centres, views = (
        _centres_and_views(kfs) if n else (np.zeros((0, 3)), np.zeros((0, 3)))
    )
    sessions = [k.session for k in kfs]
    pairs: dict[tuple[int, int], str] = {}

    def add(i: int, j: int, kind: str) -> None:
        a, b = (i, j) if i < j else (j, i)
        if a != b and (a, b) not in pairs:
            pairs[(a, b)] = kind

    by_session: dict[str, list[int]] = {}
    by_frame: dict[str, list[int]] = {}
    for i, k in enumerate(kfs):
        by_session.setdefault(k.session, []).append(i)
        if k.T_A_Cgl is not None:
            by_frame.setdefault(k.frame, []).append(i)
    cos_max = math.cos(math.radians(cfg.prior_max_view_angle_deg))
    for idx in by_session.values():
        for p, i in enumerate(idx):
            for j in idx[p + 1 : p + 1 + cfg.sequential_window]:
                add(i, j, SEQUENTIAL)
    for idx in by_frame.values():
        c, v = centres[idx], views[idx]
        dist = np.linalg.norm(c[:, None] - c[None], axis=-1)
        dy = np.abs(c[:, None, 1] - c[None, :, 1])
        cosv = v @ v.T
        close = (
            (dist < cfg.prior_max_distance_m)
            & (cosv > cos_max)
            & (dy < cfg.prior_max_height_m)
        )
        for a, b in zip(*np.nonzero(np.triu(close, 1)), strict=True):
            add(idx[a], idx[b], PRIOR)

    rejected = {"floor": 0, "prior_distance": 0}
    if desc is not None and n > 1:
        d = desc.astype(np.float32)
        sim = d @ d.T
        np.fill_diagonal(sim, -np.inf)
        k = min(cfg.retrieval_top_k, n - 1)
        top = np.argpartition(-sim, k - 1, axis=1)[:, :k]
        for i in range(n):
            for j in top[i]:
                j = int(j)
                if not floor_ok(kfs[i], kfs[j], climbing, bridges):
                    rejected["floor"] += 1
                    continue
                # NaN (no pose) compares false, so the gate passes.
                if kfs[i].frame == kfs[j].frame and (
                    np.linalg.norm(centres[i] - centres[j])
                    >= cfg.retrieval_max_prior_distance_m
                ):
                    rejected["prior_distance"] += 1
                    continue
                add(i, j, RETRIEVAL)
    if desc is not None and n > 1 and cfg.cross_session_top_k > 0:
        sess = np.array(sessions)
        frame = np.array([k.frame for k in kfs])
        floor = np.array([-1 if k.floor is None else k.floor for k in kfs])
        bridge = np.array([k.session in bridges for k in kfs])
        climb = np.array([k.id in climbing for k in kfs])
        for i in range(n):
            if climb[i] or floor[i] < 0:
                continue
            ok = (frame != frame[i]) & (floor == floor[i]) & ~climb
            if bridge[i]:
                ok &= ~bridge | (sess == sess[i])
            idx = np.nonzero(ok)[0]
            if not len(idx):
                continue
            k = min(cfg.cross_session_top_k, len(idx))
            best = idx[np.argpartition(-sim[i, idx], k - 1)[:k]]
            for j in best:
                add(i, int(j), CROSS)
    # Within one continuous session, sequential and prior pairs may span a
    # floor change (a staircase); anything else across floors breaks rule 3.
    violations = sum(
        1
        for (i, j), kind in pairs.items()
        if (kind in (RETRIEVAL, CROSS) or sessions[i] != sessions[j])
        and not floor_ok(kfs[i], kfs[j], climbing, bridges)
    )
    kinds = {
        t: sum(v == t for v in pairs.values())
        for t in (SEQUENTIAL, PRIOR, RETRIEVAL, CROSS)
    }
    cross = sum(1 for (i, j) in pairs if sessions[i] != sessions[j])
    stats = {
        "pairs": len(pairs),
        "per_keyframe": 2 * len(pairs) / max(1, n),
        "by_rule": kinds,
        "cross_session": cross,
        "retrieval_rejected": rejected,
        "floor_rule_violations": violations,
    }
    return pairs, stats


def write(pairs: dict[tuple[int, int], str], names: list[str], out: Path) -> None:
    lines = [f"{names[i]} {names[j]}" for (i, j) in sorted(pairs)]
    (out / "pairs.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "pairs.jsonl").write_text(
        "".join(
            json.dumps({"i": i, "j": j, "rule": r}) + "\n"
            for (i, j), r in sorted(pairs.items())
        ),
        encoding="utf-8",
    )
