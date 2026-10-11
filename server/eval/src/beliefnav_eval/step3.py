"""Step 3 evaluation of the need engine on simulation (E-03-01 to E-03-05).

Run from ``server/``:  uv run python -m beliefnav_eval.step3

Two data protocols. *Exchangeable*: the training templates are fixed and the
remaining needs are split at random by need, which is the setting the
conformal guarantee assumes. *Template shift*: templates are assigned to
splits at random per intent (docs/07 §9 data hygiene), so test phrasings are
never seen in calibration. Each protocol is repeated over several random
splits.
"""

from __future__ import annotations

import argparse
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from beliefnav_core import calibration as cal
from beliefnav_core.config import NeedConfig, RoutingConfig
from beliefnav_core.config.base import Config
from beliefnav_core.paths import repo_root
from beliefnav_eval.reporting import Report, pct, record
from beliefnav_need.cards import cards
from beliefnav_need.certify import ReplayItem, Theta, certify, replay
from beliefnav_need.distances import Distances
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.fit import fit, labels
from beliefnav_need.model import PromptTemplate
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.retrieval import Retriever
from beliefnav_need.search import (
    choose_set,
    fit_cost_aware,
    fit_thresholds,
    set_cost,
)
from beliefnav_need.stub import StubModel, StubModelConfig
from beliefnav_sim import need_world as nw
from beliefnav_sim.need_sessions import (
    NeedSessionConfig,
    replay_items,
    verifier_calibrations,
)

GREEDY = ("nearest", "probability", "ratio")


class Step3Config(Config):
    n_needs: int = 24000
    seed: int = 2026
    item_seed: int = 7
    repeats: int = 10
    walk_repeats: int = 5
    ltt_repeats: int = 3
    alphas: tuple[float, ...] = (0.05, 0.1, 0.2)
    # Shares of the non-training needs in the exchangeable protocol.
    cal1_share: float = 0.4
    cal2_share: float = 0.2
    walk_alpha: float = 0.1
    ltt_levels: tuple[float, ...] = (0.02, 0.05, 0.1, 0.15, 0.2, 0.3)
    ltt_taus: tuple[float, ...] = (0.3, 0.5, 0.7, 0.85)
    tradeoff_levels: tuple[float, ...] = (0.02, 0.05, 0.1, 0.15, 0.2, 0.3)
    # NFR-COV-01 band [1 - alpha - low, 1 - alpha + high]; NFR-COV-02 median.
    band_low: float = 0.02
    band_high: float = 0.05
    nfr_median_size: float = 3.0
    reliability_bins: int = 10


@dataclass
class Ctx:
    cfg: Step3Config
    need_cfg: NeedConfig
    sim: NeedSessionConfig
    world: nw.NeedWorld
    needs: list[nw.Need]
    embedder: HashingEmbedder
    pipe: NeedPipeline
    dist: Distances


@dataclass(frozen=True)
class Split:
    name: str
    train: list[nw.Need]
    cal1: list[nw.Need]
    cal2: list[nw.Need]
    test: list[nw.Need]


def exchangeable(ctx: Ctx, r: int) -> Split:
    train = [n for n in ctx.needs if n.split == "train"]
    rest = [n for n in ctx.needs if n.split != "train"]
    order = np.random.default_rng(ctx.cfg.seed + 1000 + r).permutation(len(rest))
    k1 = int(ctx.cfg.cal1_share * len(rest))
    k2 = k1 + int(ctx.cfg.cal2_share * len(rest))
    pick = [rest[i] for i in order]
    return Split(f"exchangeable-{r}", train, pick[:k1], pick[k1:k2], pick[k2:])


def template_shift(ctx: Ctx, r: int) -> Split:
    needs = nw.resplit(ctx.needs, ctx.cfg.seed + 2000 + r)
    by = defaultdict(list)
    for n in needs:
        by[n.split].append(n)
    return Split(f"template-{r}", by["train"], by["cal1"], by["cal2"], by["test"])


def items(ctx: Ctx, needs: Sequence[nw.Need]) -> list[ReplayItem]:
    return replay_items(
        ctx.world,
        ctx.pipe,
        needs,
        ctx.dist,
        ctx.need_cfg,
        ctx.sim,
        ctx.cfg.item_seed,
    )


def scorable(xs: Sequence[ReplayItem]) -> list[ReplayItem]:
    """Needs inside the coverage statement: not a named lookup, satisfiable."""
    return [x for x in xs if not x.problem.exclusive and x.satisfiable]


def coverage(ctx: Ctx, cal1, test, lam: float, alpha: float) -> dict[str, Any]:
    th = fit_thresholds(cal1, lam, alpha, ctx.need_cfg)
    per = defaultdict(list)
    sizes = []
    for x in scorable(test):
        members = choose_set(x.problem, th, lam, ctx.need_cfg)
        per[x.problem.need_class].append(bool(x.satisfies[members].any()))
        sizes.append(len(members))
    return {
        "per_class": {c: float(np.mean(v)) for c, v in per.items()},
        "n": {c: len(v) for c, v in per.items()},
        "overall": float(np.mean([h for v in per.values() for h in v])),
        "median_size": float(np.median(sizes)),
        "mean_size": float(np.mean(sizes)),
        "clarify": float(np.mean([s > ctx.need_cfg.max_set_size for s in sizes])),
        "empty": float(np.mean([s == 0 for s in sizes])),
        "pooled_classes": list(th.pooled_classes),
        "qhat": th.qhat,
    }


def e01_coverage(ctx: Ctx, rep: Report, figs: Path) -> dict[str, Any]:
    cfg = ctx.cfg
    out: dict[str, Any] = {}
    for proto, make in (("exchangeable", exchangeable), ("template", template_shift)):
        runs = []
        for r in range(cfg.repeats):
            sp = make(ctx, r)
            fit(ctx.pipe, sp.train, ctx.embedder)
            c1, te = items(ctx, sp.cal1), items(ctx, sp.test)
            runs.append({a: coverage(ctx, c1, te, 0.0, a) for a in cfg.alphas})
        out[proto] = runs
    classes = ctx.need_cfg.need_classes

    def summary(proto: str, a: float, c: str) -> tuple[float, float, float]:
        v = [r[a]["per_class"].get(c, np.nan) for r in out[proto]]
        lo, hi = 1 - a - cfg.band_low, 1 - a + cfg.band_high
        inside = np.mean([lo <= x <= hi for x in v])
        return float(np.nanmean(v)), float(np.nanstd(v)), float(inside)

    rows = []
    for a in cfg.alphas:
        for c in classes:
            ex = summary("exchangeable", a, c)
            ts = summary("template", a, c)
            n = int(np.mean([r[a]["n"].get(c, 0) for r in out["exchangeable"]]))
            ok = 1 - a - cfg.band_low <= ex[0] <= 1 - a + cfg.band_high
            own = np.mean([c in r[a]["qhat"] for r in out["exchangeable"]])
            rows.append(
                [
                    a,
                    c,
                    n,
                    pct(float(own), 0),
                    f"{ex[0]:.3f} (sd {ex[1]:.3f})",
                    pct(ex[2], 0),
                    "yes" if ok else "no",
                    f"{ts[0]:.3f} (sd {ts[1]:.3f})",
                    pct(ts[2], 0),
                ]
            )
    rep.add(
        "## E-03-01 Coverage per class (size-minimal sets, lambda = 0)",
        "",
        f"Mean over {cfg.repeats} random splits per protocol; coverage is the share of "
        "satisfiable test needs whose set holds at least one satisfying place, per "
        "Mondrian class (the class the classifier assigns). Band: NFR-COV-01, "
        f"[1 - alpha - {cfg.band_low}, 1 - alpha + {cfg.band_high}]. 'In band' counts "
        "single splits; 'mean in band' is the criterion of STEPS.md. 'Own threshold' is the "
        "share of splits in which the class had enough calibration needs for its own "
        "threshold (otherwise the pooled one is used).",
        "",
    )
    rep.table(
        [
            "alpha",
            "class",
            "test needs",
            "own threshold",
            "exchangeable coverage",
            "splits in band",
            "mean in band",
            "template-shift coverage",
            "splits in band",
        ],
        rows,
    )
    fig, axes = plt.subplots(1, len(classes), figsize=(3.2 * len(classes), 3.2))
    for ax, c in zip(np.atleast_1d(axes), classes, strict=True):
        for proto, style in (("exchangeable", "o-"), ("template", "s--")):
            m = [summary(proto, a, c)[0] for a in cfg.alphas]
            s = [summary(proto, a, c)[1] for a in cfg.alphas]
            ax.errorbar(cfg.alphas, m, yerr=s, fmt=style, label=proto, capsize=3)
        xs = np.array(cfg.alphas)
        ax.fill_between(
            xs, 1 - xs - cfg.band_low, 1 - xs + cfg.band_high, alpha=0.2, color="grey"
        )
        ax.set_title(c)
        ax.set_xlabel("alpha")
    np.atleast_1d(axes)[0].set_ylabel("coverage")
    np.atleast_1d(axes)[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(figs / "step03_coverage.png", dpi=130)
    plt.close(fig)
    rep.add("![Coverage per class](figures/step03_coverage.png)", "")
    return out


def e02_sizes(ctx: Ctx, cov: dict[str, Any], rep: Report) -> dict[str, Any]:
    cfg = ctx.cfg
    rows = []
    out = {}
    for proto in ("exchangeable", "template"):
        for a in cfg.alphas:
            runs = cov[proto]
            med = float(np.mean([r[a]["median_size"] for r in runs]))
            mean = float(np.mean([r[a]["mean_size"] for r in runs]))
            clar = float(np.mean([r[a]["clarify"] for r in runs]))
            empty = float(np.mean([r[a]["empty"] for r in runs]))
            out[f"{proto}/{a}"] = {
                "median": med,
                "mean": mean,
                "clarify": clar,
                "empty": empty,
            }
            rows.append([proto, a, f"{med:.1f}", f"{mean:.2f}", pct(clar), pct(empty)])
    rep.add(
        "## E-03-02 Set sizes and clarification",
        "",
        f"NFR-COV-02 asks for a median set size of at most {cfg.nfr_median_size:.0f} at "
        f"alpha 0.1. A set larger than {ctx.need_cfg.max_set_size} triggers one "
        "clarifying question; an empty set sends the person to the help desk.",
        "",
    )
    rep.table(
        ["protocol", "alpha", "median size", "mean size", "clarify rate", "empty sets"],
        rows,
    )
    return out


def realised(
    ctx: Ctx, xs: Sequence[ReplayItem], theta: Theta, th, calib, rule=None
) -> dict[str, float]:
    res = [replay(x, theta, th, calib, ctx.need_cfg, rule=rule) for x in xs]
    return {
        "walk": float(np.mean([r.outcome.walked_m for r in res])),
        "bad": float(np.mean([r.bad for r in res])),
        "checks": float(np.mean([r.outcome.user_checks for r in res])),
        "asked": float(np.mean([r.asked for r in res])),
    }


def e03_walking(ctx: Ctx, rep: Report, figs: Path) -> dict[str, Any]:
    cfg, ncfg = ctx.cfg, ctx.need_cfg
    a = cfg.walk_alpha
    tau = ncfg.verifier_accept
    runs = []
    curve = None
    for r in range(cfg.walk_repeats):
        sp = exchangeable(ctx, r)
        fit(ctx.pipe, sp.train, ctx.embedder)
        c1, c2, te = items(ctx, sp.cal1), items(ctx, sp.cal2), items(ctx, sp.test)
        ca = fit_cost_aware(c1, c2, a, ncfg)
        calib = verifier_calibrations((tau,), ctx.sim, cfg.item_seed + r)[tau]
        xs = scorable(te)
        row: dict[str, Any] = {"lambda_star": ca.lam, "cal2_cost": ca.mean_cost}
        for name, lam in (("size_minimal", 0.0), ("cost_aware", ca.lam)):
            th = ca.thresholds[lam]
            sets = [choose_set(x.problem, th, lam, ncfg) for x in xs]
            row[name] = {
                "coverage": float(
                    np.mean(
                        [x.satisfies[s].any() for x, s in zip(xs, sets, strict=True)]
                    )
                ),
                "mean_size": float(np.mean([len(s) for s in sets])),
                "expected_cost": float(
                    np.mean(
                        [
                            set_cost(x.problem, s, ncfg)
                            for x, s in zip(xs, sets, strict=True)
                        ]
                    )
                ),
                **realised(ctx, xs, Theta(lam, a, tau), th, calib),
            }
        th = ca.thresholds[ca.lam]
        row["greedy"] = {
            g: realised(ctx, xs, Theta(ca.lam, a, tau), th, calib, rule=g)
            for g in GREEDY
        }
        runs.append(row)
        if r == 0:
            curve = {}
            for lam in ncfg.lambda_grid:
                pts = []
                for level in cfg.tradeoff_levels:
                    tl = fit_thresholds(c1, lam, level, ncfg)
                    cov = np.mean(
                        [
                            x.satisfies[choose_set(x.problem, tl, lam, ncfg)].any()
                            for x in xs
                        ]
                    )
                    walk = realised(ctx, xs, Theta(lam, level, tau), tl, calib)["walk"]
                    pts.append((float(cov), walk))
                curve[lam] = pts
    saving = [1 - r["cost_aware"]["walk"] / r["size_minimal"]["walk"] for r in runs]
    dp_vs_greedy = [
        1 - r["cost_aware"]["walk"] / min(r["greedy"][g]["walk"] for g in GREEDY)
        for r in runs
    ]
    rows = []
    for r_i, r in enumerate(runs):
        rows.append(
            [
                r_i,
                r["lambda_star"],
                f"{r['size_minimal']['coverage']:.3f} / {r['cost_aware']['coverage']:.3f}",
                f"{r['size_minimal']['mean_size']:.2f} / {r['cost_aware']['mean_size']:.2f}",
                f"{r['size_minimal']['walk']:.1f} / {r['cost_aware']['walk']:.1f}",
                pct(saving[r_i]),
                " / ".join(f"{r['greedy'][g]['walk']:.1f}" for g in GREEDY),
                pct(dp_vs_greedy[r_i]),
            ]
        )
    rep.add(
        "## E-03-03 Walking at equal coverage",
        "",
        f"Alpha {a}, exchangeable protocol, {cfg.walk_repeats} splits. Lambda is chosen "
        "on the second calibration split (D-0055). Walking is realised on test needs by "
        "replaying the whole loop from the true start: set, clarifying question, DP order, "
        f"verifier at tau_v {tau} with the one-tap check, help-desk fallback. Greedy "
        "baselines visit the cost-aware set in rule order (nearest, most probable, best "
        "probability per metre).",
        "",
    )
    rep.table(
        [
            "split",
            "lambda*",
            "coverage (lambda 0 / lambda*)",
            "mean set size",
            "mean walk m",
            "walk saved",
            "greedy walk m (nearest / probability / ratio)",
            "DP vs best greedy",
        ],
        rows,
    )
    rep.add(
        f"Walking saved by the cost-aware sets: mean {pct(float(np.mean(saving)))} "
        f"(sd {pct(float(np.std(saving)))}), better in {sum(s > 0 for s in saving)} of "
        f"{len(saving)} splits. DP against the best greedy rule: mean "
        f"{pct(float(np.mean(dp_vs_greedy)))}.",
        "",
    )
    fig, ax = plt.subplots(figsize=(5, 3.6))
    for lam, pts in (curve or {}).items():
        ax.plot([p[0] for p in pts], [p[1] for p in pts], "o-", label=f"lambda {lam}")
    ax.set_xlabel("coverage on test needs")
    ax.set_ylabel("mean walking (m)")
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(figs / "step03_tradeoff.png", dpi=130)
    plt.close(fig)
    rep.add("![Coverage and walking](figures/step03_tradeoff.png)", "")
    return {
        "runs": runs,
        "saving": saving,
        "dp_vs_greedy": dp_vs_greedy,
        "curve": curve,
    }


def e04_ltt(ctx: Ctx, rep: Report) -> dict[str, Any]:
    cfg, ncfg = ctx.cfg, ctx.need_cfg
    grid = [
        Theta(lam, level, tau)
        for lam in ncfg.lambda_grid
        for level in cfg.ltt_levels
        for tau in cfg.ltt_taus
    ]
    runs = []
    plans = [(exchangeable, r) for r in range(cfg.ltt_repeats)]
    plans.append((template_shift, 0))
    for make, r in plans:
        sp = make(ctx, r)
        fit(ctx.pipe, sp.train, ctx.embedder)
        c1, c2, te = items(ctx, sp.cal1), items(ctx, sp.cal2), items(ctx, sp.test)

        @cache
        def thresholds(lam: float, level: float, c1=c1):
            return fit_thresholds(c1, lam, level, ncfg)

        calibs = verifier_calibrations(cfg.ltt_taus, ctx.sim, cfg.item_seed + r)
        cert = certify(c1, c2, grid, thresholds, calibs, ncfg)
        fresh = {}
        for i in cert.certified:
            th = grid[i]
            fresh[i] = realised(
                ctx, te, th, thresholds(th.lam, th.level), calibs[th.tau_v]
            )
        hold = [fresh[i]["bad"] <= ncfg.alpha_out for i in cert.certified]
        row: dict[str, Any] = {
            "split": sp.name,
            "certified": len(cert.certified),
            "grid": len(grid),
            "hold": int(sum(hold)),
            "max_fresh_risk": max((f["bad"] for f in fresh.values()), default=None),
        }
        if cert.chosen is not None:
            i = grid.index(cert.chosen)
            th = cert.chosen
            confirm = [
                replay(
                    x,
                    th,
                    thresholds(th.lam, th.level),
                    calibs[th.tau_v],
                    ncfg,
                    confirm_on_arrival=True,
                ).bad
                for x in te
            ]
            row.update(
                chosen=[th.lam, th.level, th.tau_v],
                chosen_cal2_risk=float(cert.risk[i]),
                chosen_fresh=fresh[i],
                chosen_confirm_risk=float(np.mean(confirm)),
            )
        runs.append(row)
    rows = []
    for row in runs:
        ch = row.get("chosen")
        f = row.get("chosen_fresh", {})
        rows.append(
            [
                row["split"],
                f"{row['certified']} of {row['grid']}",
                f"{row['hold']} of {row['certified']}",
                "n/a"
                if row["max_fresh_risk"] is None
                else f"{row['max_fresh_risk']:.3f}",
                "none" if ch is None else f"({ch[0]}, {ch[1]}, {ch[2]})",
                "" if ch is None else f"{f['bad']:.3f}",
                "" if ch is None else f"{f['walk']:.1f}",
                "" if ch is None else f"{f['checks']:.2f}",
                "" if ch is None else f"{row['chosen_confirm_risk']:.3f}",
            ]
        )
    rep.add(
        "## E-03-04 Certified loop (Learn-then-Test)",
        "",
        f"Grid: lambda in {list(ncfg.lambda_grid)}, set level in {list(cfg.ltt_levels)}, "
        f"tau_v in {list(cfg.ltt_taus)}. alpha_out {ncfg.alpha_out}, delta {ncfg.delta}. "
        "Settings are ordered by replayed risk on the first calibration split and "
        "certified on the second; 'hold' counts certified settings whose bad-outcome "
        "rate on fresh test needs is at most alpha_out. The chosen setting is the "
        "certified one with the least walking; the last column replaces the verifier "
        "by the one-tap confirmation at arrival.",
        "",
    )
    rep.table(
        [
            "split",
            "certified",
            "hold on fresh needs",
            "max fresh risk",
            "chosen (lambda, level, tau_v)",
            "fresh risk",
            "walk m",
            "checks per need",
            "risk with confirmation",
        ],
        rows,
    )
    return {"runs": runs}


def e05_calibration(ctx: Ctx, rep: Report, figs: Path) -> dict[str, Any]:
    cfg = ctx.cfg
    sp = exchangeable(ctx, 0)
    fit(ctx.pipe, sp.train, ctx.embedder)
    s_rel, y_rel, p_now, y_now = [], [], [], []
    for n in sp.test:
        sc = ctx.pipe.score(n.text, n.time_local)
        if sc.need_class not in ctx.need_cfg.need_classes:
            continue
        s_rel.append(sc.s_cal)
        y_rel.append(labels(ctx.pipe, sc.raw, n.relevant))
        p_now.append(sc.p)
        y_now.append(labels(ctx.pipe, sc.raw, n.satisfying))
    curves = {
        "s_tilde vs relevant": cal.reliability_curve(
            np.concatenate(s_rel),
            np.concatenate(y_rel).astype(float),
            cfg.reliability_bins,
        ),
        "p vs satisfying now": cal.reliability_curve(
            np.concatenate(p_now),
            np.concatenate(y_now).astype(float),
            cfg.reliability_bins,
        ),
    }
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.6))
    for ax, (name, c) in zip(axes, curves.items(), strict=True):
        used = c.count > 0
        ax.plot([0.0, 1.0], [0.0, 1.0], color="0.6", linewidth=1.0)
        ax.plot(c.confidence[used], c.frequency[used], marker="o")
        ax.set_xlabel("predicted probability")
        ax.set_ylabel("observed frequency")
        ax.set_title(f"{name} (ECE {c.ece:.3f})", fontsize=9)
    fig.tight_layout()
    fig.savefig(figs / "step03_reliability.png", dpi=130)
    plt.close(fig)
    rep.add(
        "## E-03-05 Calibration of the need scores",
        "",
        "All (need, candidate) pairs of the test split, exchangeable protocol, split 0. "
        "`s_tilde` is calibrated against 'a place of the right kind'; `p = s_tilde a_c` "
        "against 'satisfies the need at that time' (opening hours, timetables and the "
        "hidden outages of the simulated world).",
        "",
    )
    rep.table(
        ["score", "pairs", "ECE"],
        [[k, int(np.sum(c.count)), f"{c.ece:.4f}"] for k, c in curves.items()],
    )
    rep.add("![Reliability](figures/step03_reliability.png)", "")
    return {k: {"ece": c.ece, "pairs": int(np.sum(c.count))} for k, c in curves.items()}


def run(cfg: Step3Config, report_dir: Path) -> None:
    started = time.time()
    need_cfg = NeedConfig()
    sim = NeedSessionConfig()
    world = nw.build()
    needs = nw.generate(world, cfg.n_needs, cfg.seed)
    embedder = HashingEmbedder()
    stub = StubModel(StubModelConfig())
    pipe = NeedPipeline(
        world.scene,
        world.timetables,
        stub,
        Retriever(cards(world.scene), embedder, need_cfg),
        need_cfg,
    )
    ctx = Ctx(
        cfg,
        need_cfg,
        sim,
        world,
        needs,
        embedder,
        pipe,
        Distances(world.nav, step_free=False),
    )
    figs = report_dir / "figures"
    figs.mkdir(parents=True, exist_ok=True)
    rep = Report()
    unsat = np.mean([not n.satisfying for n in needs])
    named = np.mean([n.need_class == "named_place" for n in needs])
    rep.add(
        "# Step 3 evaluation on simulation",
        "",
        "*Simulated results.* The need world of D-0053 (the worst-case synthetic PJ "
        "building plus objects, opening hours, timetables and hidden outages) and "
        f"{cfg.n_needs} synthetic needs from 12 intents and named rooms, 8 phrasing "
        "templates each, with small surface variation. The model is the deterministic "
        "stub of D-0053; the embedder is feature hashing. Real needs come from the "
        "formative study (Step 6) and NeedQA (Step 13). Raw outputs are under "
        "`$BELIEFNAV_DATA/experiments/E-03-0x/`, each with a `run.json`. Regenerate "
        "with `uv run python -m beliefnav_eval.step3` (from `server/`).",
        "",
        f"Of all needs, {pct(float(named))} name a room (lookups outside the conformal "
        f"layer, D-0054) and {pct(float(unsat))} cannot be satisfied anywhere at their "
        "time (outside the coverage statement; the help desk is the right answer).",
        "",
    )
    configs: dict[str, Config] = {
        "step3": cfg,
        "need": need_cfg,
        "routing": RoutingConfig(),
        "sessions": sim,
        "world": world.cfg,
        "stub": stub.cfg,
        "hashing": embedder.cfg,
    }
    extra = {
        "map_version": world.scene.map_version,
        "model": stub.name,
        "prompt_templates": {
            n: PromptTemplate.load(n).sha256 for n in ("score", "expand")
        },
        "data": f"synthetic needs, seed {cfg.seed}",
    }
    cov = e01_coverage(ctx, rep, figs)
    record("E-03-01", configs, cov, extra)
    sizes = e02_sizes(ctx, cov, rep)
    record("E-03-02", configs, sizes, extra)
    walk = e03_walking(ctx, rep, figs)
    record("E-03-03", configs, walk, extra)
    ltt = e04_ltt(ctx, rep)
    record("E-03-04", configs, ltt, extra)
    calib = e05_calibration(ctx, rep, figs)
    out = record("E-03-05", configs, calib, extra)
    rep.add(f"*Run time: {time.time() - started:.0f} s on the development laptop.*", "")
    (report_dir / "step03.md").write_text("\n".join(rep.lines), encoding="utf-8")
    (out / "step03.md").write_text("\n".join(rep.lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    parser.add_argument("--quick", action="store_true", help="a small smoke run")
    args = parser.parse_args()
    cfg = Step3Config()
    if args.quick:
        cfg = cfg.model_copy(
            update={"n_needs": 4000, "repeats": 2, "walk_repeats": 1, "ltt_repeats": 1}
        )
    run(cfg, args.report_dir)


if __name__ == "__main__":
    main()
