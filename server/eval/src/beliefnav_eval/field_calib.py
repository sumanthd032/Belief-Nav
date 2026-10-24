"""S11.4 calibration from the field data there is (docs/07 §9, STEPS S11.4).

Three checks on the campus day's sessions, as far as they carry labels:

1. ``p_correct`` per walk (D-0158): the reliability of the server's top
   answers against map truth, each walk alone, and a leave-one-walk-out
   Platt layer on ``logit(p_correct)`` to see whether a refit would help a
   walk it has not seen.
2. The fused floor posterior (docs/07 §3.4d, E-02-07): its top-label
   reliability on the replayed ticks and the floor temperature that
   minimises the log loss of the true floor.
3. Learn-then-Test for ``tau_commit`` (docs/07 §3.5, E-02-04) with a tick
   level loss: a tick is lost when it is committed at ``tau`` and wrong.
   Ticks of one walk are dependent, so the unit is a block of ``block_s``
   seconds (its loss the share of lost ticks) and only ticks scored against
   map truth count: the ARCore window fit carries start-up jumps that are
   not belief errors (E-11-05).

Inputs are ``session_fixes`` outputs (labelled answers) and ``session_replay``
outputs of the same sessions (ticks). Nothing here changes a served
calibrator or a phone threshold; the report says what the data support.

Run from ``server/``:
    uv run python -m beliefnav_eval.field_calib --out DIR \\
        --pair FIXES_DIR:REPLAY_DIR ...
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
from pathlib import Path

import numpy as np

from beliefnav_core import calibration as cal
from beliefnav_core.calibration.calibrators import LogisticCalibrator
from beliefnav_core.config import Config
from beliefnav_eval import metrics, runs


class FieldCalibConfig(Config):
    ece_bins: int = 10
    # Walks with fewer judged answers get no held-out Platt check.
    min_walk_answers: int = 20
    # p_correct is clipped away from 0 and 1 before its logit.
    p_clip: float = 1e-4
    # LTT unit: ticks of one walk within this many seconds share a block.
    block_s: float = 30.0
    # Misleading-tick rate target and failure probability (as E-02-04).
    alpha: float = 0.01
    delta: float = 0.1
    taus: tuple[float, ...] = (
        0.5,
        0.6,
        0.7,
        0.8,
        0.9,
        0.95,
        0.97,
        0.98,
        0.99,
        0.995,
        0.999,
    )


def answers(fixes_dir: Path) -> list[dict]:
    """Top answers with a map-truth label: session, t_ns, p_correct, correct."""
    out = []
    for line in (fixes_dir / "fixes.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        hs = r.get("hypotheses") or []
        if not r.get("has_reference") or not hs or hs[0].get("correct") is None:
            continue
        out.append(
            {
                "session": r["session"],
                "t_ns": int(r["t_ns"]),
                "p": float(hs[0]["p_correct"]),
                "y": bool(hs[0]["correct"]),
            }
        )
    return out


def reliability(p: np.ndarray, y: np.ndarray, cfg: FieldCalibConfig) -> dict:
    curve = cal.reliability_curve(p, y.astype(np.float64), cfg.ece_bins)
    return {
        "n": len(p),
        "accuracy": float(y.mean()) if len(y) else None,
        "mean_p": float(p.mean()) if len(p) else None,
        "ece": float(curve.ece) if len(p) else None,
    }


def logit(p: np.ndarray, cfg: FieldCalibConfig) -> np.ndarray:
    q = np.clip(p, cfg.p_clip, 1.0 - cfg.p_clip)
    return np.log(q / (1.0 - q))


def p_correct_report(rows: list[dict], cfg: FieldCalibConfig) -> dict:
    p = np.array([r["p"] for r in rows])
    y = np.array([r["y"] for r in rows])
    walks = sorted({r["session"] for r in rows})
    doc: dict = {"pooled": reliability(p, y, cfg), "walks": {}}
    for w in walks:
        m = np.array([r["session"] == w for r in rows])
        d = reliability(p[m], y[m], cfg)
        rest = ~m
        # A Platt layer needs both outcomes in its training walks.
        if m.sum() >= cfg.min_walk_answers and len(set(y[rest].tolist())) == 2:
            platt = LogisticCalibrator.fit(logit(p[rest], cfg), y[rest])
            q = platt.predict(logit(p[m], cfg))
            d["held_out_platt"] = reliability(q, y[m], cfg)
        doc["walks"][w] = d
    return doc


def load_ticks(replay_dir: Path, session: str) -> list[runs.Tick]:
    path = replay_dir / f"{session}.ticks.jsonl"
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            d = json.loads(line)
            d["components"] = [tuple(c) for c in d.get("components") or []]
            out.append(runs.Tick(**d))
    return out


def map_truth_ticks(
    ticks: list[runs.Tick], query_s: list[float], has_truth: list[bool]
) -> list[runs.Tick]:
    """Ticks whose latest recorded query (the scorer's truth) is map truth."""
    keep = []
    for t in ticks:
        i = bisect.bisect_right(query_s, t.t_s + 1e-6) - 1
        if i >= 0 and has_truth[i]:
            keep.append(t)
    return keep


def blocks(ticks: list[runs.Tick], block_s: float) -> list[list[runs.Tick]]:
    out: dict[int, list[runs.Tick]] = {}
    for t in ticks:
        out.setdefault(math.floor(t.t_s / block_s), []).append(t)
    return [out[k] for k in sorted(out)]


def ltt_report(walk_ticks: dict[str, list[runs.Tick]], cfg: FieldCalibConfig) -> dict:
    units = [b for ts in walk_ticks.values() for b in blocks(ts, cfg.block_s)]
    order = sorted(cfg.taus, reverse=True)
    losses = np.array(
        [
            [
                sum(metrics.committed_at(t, tau) and not t.correct for t in b) / len(b)
                for b in units
            ]
            for tau in order
        ]
    )
    res = cal.learn_then_test(
        losses,
        cfg.alpha,
        cfg.delta,
        method="fixed_sequence",
        pvalue="hoeffding_bentkus",
    )
    # With no loss at all the Hoeffding term certifies once
    # (1 - alpha)^n <= delta.
    need = math.ceil(math.log(cfg.delta) / math.log(1.0 - cfg.alpha))
    return {
        "blocks": len(units),
        "ticks": int(sum(len(b) for b in units)),
        "risk": {str(t): float(r.mean()) for t, r in zip(order, losses, strict=True)},
        "pvalues": {str(t): float(p) for t, p in zip(order, res.pvalues, strict=True)},
        "certified": [order[i] for i in res.certified],
        "blocks_needed_at_zero_loss": need,
    }


def floor_report(ticks: list[runs.Tick], cfg: FieldCalibConfig) -> dict:
    with_c = [t for t in ticks if t.components]
    floors = sorted(
        {f for t in with_c for f, _ in t.components} | {t.true_floor for t in with_c}
    )
    comps = [t.components for t in with_c]
    labels = np.array([floors.index(t.true_floor) for t in with_c])
    before = metrics.floor_reliability(comps, labels, floors, 1.0)
    t_fit = metrics.fit_floor_temperature(comps, labels, floors)
    after = metrics.floor_reliability(comps, labels, floors, t_fit)
    probs = np.array([metrics.floor_posterior(c, floors, 1.0) for c in comps])
    return {
        "ticks": len(with_c),
        "floors": floors,
        "top_floor_correct": float((probs.argmax(axis=1) == labels).mean()),
        "ece_t1": float(before.ece),
        "fitted_temperature": t_fit,
        "ece_fitted": float(after.ece),
        "wrong_top_floor_ticks": int((probs.argmax(axis=1) != labels).sum()),
    }


def run(pairs: list[tuple[Path, Path]], out: Path, cfg: FieldCalibConfig, exp_id=None):
    rows: list[dict] = []
    all_ticks: list[runs.Tick] = []
    walk_ticks: dict[str, list[runs.Tick]] = {}
    for fixes_dir, replay_dir in pairs:
        labelled = answers(fixes_dir)
        rows += labelled
        flags: dict[str, list[tuple[int, bool]]] = {}
        for line in (fixes_dir / "fixes.jsonl").read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                flags.setdefault(r["session"], []).append(
                    (int(r["t_ns"]), bool(r.get("has_reference")))
                )
        for sid, qs in flags.items():
            if not (replay_dir / f"{sid}.ticks.jsonl").exists():
                continue
            qs.sort()
            ticks = load_ticks(replay_dir, sid)
            all_ticks += ticks
            t0 = session_t0(fixes_dir, sid)
            q_s = [(t - t0) * 1e-9 for t, _ in qs]
            walk_ticks[sid] = map_truth_ticks(ticks, q_s, [h for _, h in qs])
    doc = {
        "config": cfg.model_dump(),
        "pairs": [[str(a), str(b)] for a, b in pairs],
        "p_correct": p_correct_report(rows, cfg),
        "floor_posterior": floor_report(all_ticks, cfg),
        "tau_commit": ltt_report(walk_ticks, cfg),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                exp_id,
                {"field_calib": cfg},
                extra={"pairs": doc["pairs"]},
            ),
            out,
        )
    return doc


def session_t0(fixes_dir: Path, sid: str) -> int:
    """The first frame time of a session, the replay's tick origin. The fixes
    run records the session folders it read."""
    manifest = json.loads((fixes_dir / "run.json").read_text())
    for s in manifest.get("sessions", []):
        path = Path(s if isinstance(s, str) else s["path"])
        if path.name.endswith(sid):
            with (path / "frames.jsonl").open() as f:
                return int(json.loads(f.readline())["t_ns"])
    raise KeyError(f"session {sid} is not in {fixes_dir / 'run.json'}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--pair", nargs="+", required=True, help="FIXES_DIR:REPLAY_DIR (same sessions)"
    )
    ap.add_argument("--exp-id", default=None, help="writes run.json (E-<step>-<nn>)")
    a = ap.parse_args(argv)
    pairs = [(Path(p.split(":")[0]), Path(p.split(":")[1])) for p in a.pair]
    doc = run(pairs, a.out, FieldCalibConfig(), a.exp_id)
    print(json.dumps({k: v for k, v in doc.items() if k != "config"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
