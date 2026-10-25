"""RQ4, need search on the PJ map (docs/09 §5.2 and §5.3, S13.4).

The checked model-drafted needs (E-12-04, D-0211) are scored once by the
service as served (``pj_need_eval``: resident model, place cards, calibrator,
classifier and thresholds fitted on the simulated building); every baseline
and policy then reads the same scores.

§5.2 baselines, on the development split (a set is "covered" when it holds a
satisfying place; a top-1 answer is a set of one):
- Keyword-cat: the candidates' keyword overlap with the need's expansions,
  minus the walking distance (``keyword_m_per_point`` metres per point), the
  ones open now, top-1.
- Embed-NN: retrieval similarity, top-1 and top-3.
- LLM-top1, LLM-top3: the calibrated model score, top-1 and top-3.
- Ours-CP: the cost-aware conformal set with the served thresholds; without
  Mondrian it uses the pooled threshold for every class.
- Ours-CP+clarify: the set narrowed by the clarifying question, answered
  with the option holding a satisfying place (else "Somewhere else").
Ranking metrics (AUROC of the score against "satisfying", top-1, MRR) and
the ECE of ``p_c`` come from the calibrated score.

§5.3 search policies over our conformal set from the need's true start, with
a perfect check at each place: DP (ours), nearest-first, most-probable-first,
best probability-to-distance ratio, and LLM-top1 then the help desk. Walking
metres to satisfaction (a failure adds the walk to the help desk and
``fallback_penalty_m``), the share ending at the help desk, places visited.

Run from ``server/`` (vLLM service running):
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.rq4 --out DIR
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np

from beliefnav_core.config import Config, NeedConfig
from beliefnav_eval.step3_llm import auroc
from beliefnav_need.clarify import OTHER, choose_question
from beliefnav_need.conformal import MondrianThresholds
from beliefnav_need.distances import Distances
from beliefnav_need.planner import plan_dp, plan_greedy
from beliefnav_need.search import choose_set


class Rq4Config(Config):
    bundle: str = "maps/bmsce_pj/bmsce_pj_v5-3274eeec/bundle"
    needs: str = "experiments/s12_3_needs/checked_kept.jsonl"
    alpha: float = 0.1
    split: str = "dev"
    top_k: int = 3
    # Keyword-cat: one overlapping keyword is worth this many walking metres.
    keyword_m_per_point: float = 20.0
    ece_bins: int = 10


def data_root() -> Path:
    return Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()


def pooled(th: MondrianThresholds) -> MondrianThresholds:
    return MondrianThresholds(th.alpha, th.delta, {}, th.n, th.pooled, ())


def mrr(score: np.ndarray, sat: np.ndarray) -> float:
    if not sat.any():
        return 0.0
    order = np.argsort(-score, kind="stable")
    return 1.0 / (1 + int(np.flatnonzero(sat[order])[0]))


def baselines(rows, th, lam, need_cfg, cfg, dist) -> dict:
    out: dict[str, dict] = {}

    def add(name, members_of):
        hits, sizes = [], []
        for d, it in rows:
            if not it.satisfiable:
                continue
            m = np.asarray(members_of(d, it), dtype=np.int64)
            hits.append(bool(it.satisfies[m].any()) if len(m) else False)
            sizes.append(len(m))
        out[name] = {
            "n": len(hits),
            "coverage": float(np.mean(hits)),
            "mean_set": float(np.mean(sizes)),
            "singleton_rate": float(np.mean([s == 1 for s in sizes])),
        }

    def top(score, k):
        return np.argsort(-score, kind="stable")[:k]

    def keyword(d, it):
        p = it.problem
        sc = p.scored
        d0 = np.where(np.isfinite(p.d0), p.d0, 1e9)
        s = sc.raw.overlap * cfg.keyword_m_per_point - d0
        s = np.where(sc.avail > 0, s, -np.inf)
        return top(s, 1)

    add("Keyword-cat", keyword)
    add("Embed-NN top-1", lambda d, it: top(it.problem.scored.raw.similarity, 1))
    add("Embed-NN top-3", lambda d, it: top(it.problem.scored.raw.similarity, 3))
    add("LLM-top1", lambda d, it: top(it.problem.p, 1))
    add("LLM-top3", lambda d, it: top(it.problem.p, cfg.top_k))
    add(
        "Ours-CP (pooled)",
        lambda d, it: choose_set(it.problem, pooled(th), lam, need_cfg),
    )
    add("Ours-CP (Mondrian)", lambda d, it: choose_set(it.problem, th, lam, need_cfg))

    asked = []

    def clarify(d, it):
        m = choose_set(it.problem, th, lam, need_cfg)
        if len(m) <= need_cfg.max_set_size:
            asked.append(False)
            return m
        q = choose_question(
            [it.problem.places[int(k)] for k in m],
            it.problem.p[m],
            need_cfg.clarify_max_options,
        )
        if q is None:
            asked.append(False)
            return m
        asked.append(True)
        for opt, g in zip(q.options, q.groups, strict=True):
            if opt != OTHER and it.satisfies[m[list(g)]].any():
                return m[list(g)]
        return m[list(q.answer(OTHER))] if OTHER in q.options else m

    add("Ours-CP+clarify", clarify)
    out["Ours-CP+clarify"]["clarification_rate"] = float(np.mean(asked))
    return out


def ranking(rows, cfg) -> dict:
    from beliefnav_core import calibration as cal

    s, y, r1, rr = [], [], [], []
    for _, it in rows:
        if it.problem.exclusive or not it.satisfiable:
            continue
        sc = it.problem.scored.s_cal
        s += sc.tolist()
        y += it.satisfies.tolist()
        r1.append(bool(it.satisfies[int(np.argmax(sc))]))
        rr.append(mrr(sc, it.satisfies))
    s, y = np.array(s), np.array(y, dtype=bool)
    return {
        "pairs": len(y),
        "auroc": auroc(s, y),
        "top1": float(np.mean(r1)),
        "mrr": float(np.mean(rr)),
        "ece_p_c": float(
            cal.reliability_curve(s, y.astype(np.float64), cfg.ece_bins).ece
        ),
    }


def policies(rows, th, lam, need_cfg, dist, help_nav) -> dict:
    res: dict[str, list] = {}
    for d, it in rows:
        p = it.problem
        if p.exclusive or not it.satisfiable:
            continue
        m = np.asarray(choose_set(p, th, lam, need_cfg), dtype=np.int64)
        if len(m) > need_cfg.dp_max_candidates:
            m = m[np.argsort(-p.p[m], kind="stable")[: need_cfg.dp_max_candidates]]
        navs = [pl.nav_node for pl in p.places]
        start = d["start_node"]
        true_d0 = dist.matrix([start], navs)[0]
        fail0 = dist.between(start, help_nav) + need_cfg.fallback_penalty_m
        sub = (p.p[m], p.d0[m], p.d[np.ix_(m, m)], p.fail0, p.fail[m])
        orders = {
            "DP (ours)": plan_dp(*sub).order if len(m) else (),
            "nearest-first": plan_greedy(*sub, rule="nearest").order if len(m) else (),
            "most-probable-first": plan_greedy(*sub, rule="probability").order
            if len(m)
            else (),
            "best ratio": plan_greedy(*sub, rule="ratio").order if len(m) else (),
            "LLM-top1, then help desk": (int(np.argmax(p.p[m])),) if len(m) else (),
        }
        for name, order in orders.items():
            walked, here, ok, visits = 0.0, None, False, 0
            for k in order:
                j = int(m[k])
                walked += true_d0[j] if here is None else p.d[here, j]
                here, visits = j, visits + 1
                if it.satisfies[j]:
                    ok = True
                    break
            if not ok:
                walked += fail0 if here is None else p.fail[here]
            res.setdefault(name, []).append((walked, not ok, visits))
    return {
        name: {
            "n": len(v),
            "mean_walk_m": float(np.mean([w for w, _, _ in v])),
            "median_walk_m": float(np.median([w for w, _, _ in v])),
            "p_fallback": float(np.mean([f for _, f, _ in v])),
            "mean_visits": float(np.mean([n for _, _, n in v])),
        }
        for name, v in res.items()
    }


def walk(p, members, satisfies, true_d0, fail0, need_cfg) -> tuple[float, bool]:
    """Realized metres along the DP order of ``members`` to the first
    satisfying place, else on to the help desk; and whether it failed."""
    from beliefnav_need.search import plan

    if len(members) == 0:
        return fail0, True
    order = plan(p, members, need_cfg).order
    walked, here = 0.0, None
    for j in order:
        walked += true_d0[j] if here is None else p.d[here, j]
        here = j
        if satisfies[j]:
            return walked, False
    # An empty order: the DP sends the person straight to the help desk.
    return (fail0 if here is None else walked + p.fail[here]), True


def clarification(rows, th, lam, need_cfg, dist, help_nav) -> dict:
    """D-0059: ask whenever the set exceeds ``max_set_size`` (served) against
    ask only when the expected DP walk saved exceeds ``clarify_cost_m``."""
    from beliefnav_need.search import plan

    res: dict[str, list] = {"always ask": [], "ask when worth it": []}
    for d, it in rows:
        p = it.problem
        if p.exclusive or not it.satisfiable:
            continue
        m = np.asarray(choose_set(p, th, lam, need_cfg), dtype=np.int64)
        if len(m) <= need_cfg.max_set_size:
            continue
        q = choose_question(
            [p.places[int(k)] for k in m], p.p[m], need_cfg.clarify_max_options
        )
        if q is None:
            continue
        navs = [pl.nav_node for pl in p.places]
        true_d0 = dist.matrix([d["start_node"]], navs)[0]
        fail0 = dist.between(d["start_node"], help_nav) + need_cfg.fallback_penalty_m
        answer = next(
            (
                g
                for o, g in zip(q.options, q.groups, strict=True)
                if o != OTHER and it.satisfies[m[list(g)]].any()
            ),
            q.groups[q.options.index(OTHER)] if OTHER in q.options else q.groups[0],
        )
        narrowed = m[list(answer)]
        asked = walk(p, narrowed, it.satisfies, true_d0, fail0, need_cfg)
        full = walk(p, m, it.satisfies, true_d0, fail0, need_cfg)
        w = p.p[m]
        expected_after = sum(
            w[list(g)].sum()
            / max(w.sum(), 1e-12)
            * plan(p, m[list(g)], need_cfg).expected_cost
            for g in q.groups
        )
        worth = (
            plan(p, m, need_cfg).expected_cost - expected_after
            > need_cfg.clarify_cost_m
        )
        cost = need_cfg.clarify_cost_m
        res["always ask"].append((asked[0] + cost, asked[1], True))
        res["ask when worth it"].append(
            (asked[0] + cost, asked[1], True) if worth else (full[0], full[1], False)
        )
    return {
        name: {
            "n": len(v),
            "mean_cost_m": float(np.mean([c for c, _, _ in v])) if v else None,
            "p_fallback": float(np.mean([f for _, f, _ in v])) if v else None,
            "asked": float(np.mean([a for _, _, a in v])) if v else None,
        }
        for name, v in res.items()
    }


def run(out: Path, cfg: Rq4Config, exp_id: str | None = None) -> dict:
    from beliefnav_api.serve import ServeConfig, cache_key
    from beliefnav_eval.pj_need_eval import PjNeedEvalConfig, items, pipeline
    from beliefnav_need.vllm import VllmModel, VllmModelConfig

    need_cfg = NeedConfig()
    fitted_path = (
        data_root() / "models/need-fitted" / f"{cache_key(ServeConfig(), need_cfg)}.pkl"
    )
    bundle = data_root() / cfg.bundle
    pipe, nav, fitted = pipeline(
        bundle, VllmModel(VllmModelConfig(timeout_s=180.0)), fitted_path, need_cfg
    )
    needs = [
        json.loads(x)
        for x in (data_root() / cfg.needs).read_text().splitlines()
        if x.strip()
    ]
    needs = [n for n in needs if n["split"] == cfg.split]
    help_desk = PjNeedEvalConfig().help_desk
    rows = items(pipe, nav, needs, help_desk, need_cfg)
    th = fitted.thresholds[cfg.alpha]
    dist = Distances(nav, step_free=False)
    help_nav = pipe.nodes[help_desk].nav_node
    doc = {
        "config": cfg.model_dump(),
        "needs": len(rows),
        "baselines": baselines(rows, th, fitted.lam, need_cfg, cfg, dist),
        "ranking": ranking(rows, cfg),
        "policies": policies(rows, th, fitted.lam, need_cfg, dist, help_nav),
        "clarification": clarification(rows, th, fitted.lam, need_cfg, dist, help_nav),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "rq4.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(run_manifest(exp_id, {"rq4": cfg, "need": need_cfg}), out)
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    a = ap.parse_args(argv)
    doc = run(a.out, Rq4Config(), a.exp_id)
    print(json.dumps({k: v for k, v in doc.items() if k != "config"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
