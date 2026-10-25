"""Step 2 evaluation on simulation (S2.8): runs experiments E-02-01 to E-02-07.

Each experiment writes run.json, metrics.json and plots under
``$BELIEFNAV_DATA/experiments/<id>/``; the summary report and small figures
go to ``server/eval/reports/``. Results are simulated and labelled so.

Run from ``server/`` after ``./gradlew :replay:installDist``:
    uv run python -m beliefnav_eval.step2
"""

from __future__ import annotations

import argparse
import gzip
import shutil
import statistics
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from beliefnav_core import calibration as cal
from beliefnav_core.config import (
    BeliefConfig,
    CommitConfig,
    Config,
    FilterConfig,
    FusionConfig,
    MixtureConfig,
)
from beliefnav_core.experiment import experiment_dir
from beliefnav_core.paths import fixtures_dir, repo_root
from beliefnav_core.schemas import eventlog as ev
from beliefnav_eval import metrics, runs
from beliefnav_eval.engine import Engine
from beliefnav_eval.reporting import Report, pct, record
from beliefnav_sim.session import SimConfig, make_scenario
from beliefnav_sim.world import World


class Step2Config(Config):
    """Every number of the Step 2 evaluation."""

    n_train: int = 100
    n_cal: int = 600
    n_test: int = 150
    n_closed_loop: int = 80
    seed_train: int = 101
    seed_cal: int = 404
    seed_test: int = 202
    seed_closed_loop: int = 505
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
    default_tau: float = 0.97
    alpha: float = 0.01
    delta: float = 0.1
    success_window_s: float = 30.0
    bootstrap_resamples: int = 2000
    decision_rate_hz: float = 2.0


def belief_ablations(base: BeliefConfig) -> dict[str, BeliefConfig]:
    """docs/09 §3.3: FULL and each ablation, one factor changed at a time."""

    def fused(**betas: float) -> BeliefConfig:
        return base.model_copy(update={"fusion": FusionConfig(**betas)})

    return {
        "full": base,
        "-text": fused(beta_text=0.0),
        "-Wi-Fi": fused(beta_wifi=0.0),
        "-motion": fused(beta_motion=0.0),
        "-map matching": fused(beta_map=0.0),
        "-floor answer": fused(beta_answer=0.0),
        "-all non-visual": fused(
            beta_text=0.0, beta_wifi=0.0, beta_motion=0.0, beta_map=0.0, beta_answer=0.0
        ),
        "-p_D": base.model_copy(
            update={
                "mixture": base.mixture.model_copy(
                    update={"use_negative_evidence": False}
                )
            }
        ),
        "-gravity gate": base.model_copy(
            update={
                "filter": base.filter.model_copy(update={"gravity_gate_deg": 180.0})
            }
        ),
        "-multi-hypothesis": base.model_copy(
            update={"mixture": MixtureConfig(max_hypotheses=1)}
        ),
    }


def _belief(base: BeliefConfig, **commit: Any) -> dict[str, Any]:
    b = base.model_copy(
        update={"commit": base.commit.model_copy(update=commit)} if commit else {}
    )
    return {"belief": b.model_dump(mode="json")}


def _bundle(case: str) -> Path:
    return fixtures_dir() / "buildings" / f"pj_sim_{case}"


def _replay(
    case: str, sessions, belief: BeliefConfig, **kw
) -> list[runs.SessionResult]:
    with Engine(_bundle(case), _belief(belief, min_weight=0.0), **kw) as eng:
        return [
            runs.run_open_loop(eng, events, sc.session_id) for sc, events, _ in sessions
        ]


def _save_logs(sessions, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for sc, events, _ in sessions:
        with gzip.open(out / f"{sc.session_id}.jsonl.gz", "wt", encoding="utf-8") as f:
            for e in events:
                f.write(ev.dump_event(e) + "\n")


def _median_ci(xs: list[float], cfg: Step2Config) -> tuple[float, float, float]:
    if len(xs) < 2:
        return (xs[0] if xs else float("nan"), float("nan"), float("nan"))
    lo, hi = cal.bootstrap_interval(
        xs, np.median, n_resamples=cfg.bootstrap_resamples, method="percentile"
    )
    return float(np.median(xs)), lo, hi


def run(cfg: Step2Config, report_dir: Path) -> None:
    started = time.time()
    sim = SimConfig()
    worlds = {case: World.pj(case) for case in ("worst", "mild")}
    figs = report_dir / "figures"
    figs.mkdir(parents=True, exist_ok=True)
    rep = Report()
    rep.add(
        "# Step 2 evaluation on simulation",
        "",
        "*Simulated results.* All numbers come from the session simulator of D-0045 on the "
        "synthetic PJ-block buildings of D-0042 (worst case: LAB 1 to 5 on every floor; mild "
        "case: only on floor 5). The Kotlin engine ran unchanged through the replay runner. "
        "Raw outputs are under `$BELIEFNAV_DATA/experiments/E-02-0x/`; each has a `run.json` "
        "with every config, its hash and the git commit. Regenerate with "
        "`uv run python -m beliefnav_eval.step2` (from `server/`).",
        "",
        "Integrity terms (docs/09 §3.1): a tick is *committed* when the heaviest hypothesis "
        "weighs at least tau and its 95% horizontal error ellipse is under 1.5 m; it is "
        "*misleading* when committed and on the wrong floor or more than 2 m off. Rates are "
        "per decision tick (2 Hz) over all sessions.",
        "",
    )

    # E-02-01: covariance inflation by NEES.
    train = runs.generate(worlds["worst"], sim, cfg.n_train, cfg.seed_train)
    nees = [x for _, events, s in train for x in metrics.fix_nees(events, s)]
    k = round(float(np.mean(nees)) / 4.0, 2)
    check = cal.nees_consistency(np.array(nees) / k, 4)
    record(
        "E-02-01",
        {"sim": sim, "eval": cfg},
        {
            "fixes": len(nees),
            "mean_nees": float(np.mean(nees)),
            "inflation": k,
            "consistent_after": check.consistent,
        },
        {"data": "simulated", "building": "pj_sim_worst"},
    )
    rep.add(
        "## E-02-01: Calibrating the server's covariance (NEES)",
        "",
        f"Over {len(nees)} correct fixes in {cfg.n_train} training sessions, the mean NEES of the "
        f"reported covariance is {np.mean(nees):.2f} for 4 degrees of freedom: the simulated server "
        f"under-reports its uncertainty. The fitted inflation is **{k}** (docs/07 §9); after it the "
        f"mean NEES is {check.mean:.2f} (consistency interval {check.lower:.2f} to {check.upper:.2f}). "
        "All later runs use this inflation unless marked *uncalibrated*.",
        "",
    )
    base = BeliefConfig(filter=FilterConfig(fix_cov_inflation=k))

    # Test sessions for both buildings.
    tests = {
        case: runs.generate(worlds[case], sim, cfg.n_test, cfg.seed_test)
        for case in worlds
    }
    _save_logs(tests["worst"], experiment_dir("E-02-02") / "logs" / "worst")
    _save_logs(tests["mild"], experiment_dir("E-02-02") / "logs" / "mild")

    # E-02-02: integrity-availability curves against the baselines.
    curves: dict[str, dict[str, list]] = {}
    results: dict[str, dict[str, list[runs.SessionResult]]] = {}
    for case, sessions in tests.items():
        full = _replay(case, sessions, base)
        single = _replay(
            case,
            sessions,
            base.model_copy(
                update={
                    "mixture": base.mixture.model_copy(update={"max_hypotheses": 1})
                }
            ),
        )
        uncal = _replay(case, sessions, BeliefConfig())
        results[case] = {"full": full, "single": single, "uncal": uncal}
        bf = [
            x
            for _, events, s in sessions
            for x in metrics.best_fix_baseline(
                events, s.fix_truth, cfg.decision_rate_hz
            )
        ]
        curves[case] = {
            name: [metrics.integrity(r, tau) for tau in cfg.taus]
            for name, r in results[case].items()
        }
        curves[case]["best_fix"] = float(np.mean(bf))
    rep.add("## E-02-02: Integrity against availability", "")
    for case in tests:
        rep.add(f"**{case.capitalize()} case** ({cfg.n_test} test sessions).", "")
        rows = []
        for i in curves[case]["full"]:
            lo, hi = i.misleading_ci
            rows.append(
                [
                    i.tau,
                    pct(i.availability),
                    f"{pct(i.misleading, 2)} ({pct(lo, 2)} to {pct(hi, 2)})",
                    pct(i.wrong_floor, 2),
                ]
            )
        rep.table(["tau", "availability", "misleading (95% CI)", "wrong floor"], rows)
        d = next(i for i in curves[case]["full"] if i.tau == cfg.default_tau)
        s1 = next(i for i in curves[case]["single"] if i.tau == cfg.default_tau)
        un = next(i for i in curves[case]["uncal"] if i.tau == cfg.default_tau)
        rep.add(
            f"At tau = {cfg.default_tau}: misleading {pct(d.misleading, 2)} at availability {pct(d.availability)}. "
            f"Baselines: *trust the best fix* is misleading on {pct(curves[case]['best_fix'])} of ticks; "
            f"a *single-hypothesis* tracker (one component) is misleading on {pct(s1.misleading, 2)} at "
            f"availability {pct(s1.availability)}; the *uncalibrated* covariance gives {pct(un.misleading, 2)} "
            f"at {pct(un.availability)}.",
            "",
        )
        ttc = [
            metrics.time_to_correct_commit(r, cfg.default_tau)
            for r in results[case]["full"]
        ]
        got = [x for x in ttc if x is not None]
        med, lo, hi = _median_ci(got, cfg)
        rep.add(
            f"Time to correct commit (tau {cfg.default_tau}): median {med:.1f} s (95% CI {lo:.1f} to {hi:.1f}); "
            f"{len(ttc) - len(got)} of {len(ttc)} sessions never commit correctly before they end.",
            "",
        )
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), layout="constrained", sharey=True)
    for ax, case in zip(axes, tests, strict=True):
        for name, label in (
            ("full", "BeliefNav"),
            ("single", "single hypothesis"),
            ("uncal", "uncalibrated"),
        ):
            pts = curves[case][name]
            ax.plot(
                [p.availability for p in pts],
                [max(p.misleading, 1e-4) for p in pts],
                marker="o",
                label=label,
            )
        ax.axhline(
            curves[case]["best_fix"],
            color="0.4",
            linestyle="--",
            label="trust the best fix",
        )
        ax.axhline(cfg.alpha, color="0.7", linestyle=":", label="1% target")
        ax.set_yscale("log")
        ax.set_xlabel("availability")
        ax.set_title(f"{case} case")
    axes[0].set_ylabel("misleading-information rate")
    axes[0].legend(fontsize=8)
    fig.savefig(figs / "step02_integrity.png", dpi=110)
    plt.close(fig)
    rep.add("![Integrity against availability](figures/step02_integrity.png)", "")
    record(
        "E-02-02",
        {"sim": sim, "eval": cfg, "belief": base},
        {
            case: {
                name: [vars(p) for p in pts] if isinstance(pts, list) else pts
                for name, pts in curves[case].items()
            }
            for case in tests
        },
        {"data": "simulated", "buildings": ["pj_sim_worst", "pj_sim_mild"]},
    )

    # E-02-03: cue ablations (worst case).
    ablations = belief_ablations(base)
    abl_rows = []
    abl_doc = {}
    for name, belief in ablations.items():
        res = (
            results["worst"]["full"]
            if name == "full"
            else _replay("worst", tests["worst"], belief)
        )
        i = metrics.integrity(res, cfg.default_tau)
        ttc = [
            x
            for x in (metrics.time_to_correct_commit(r, cfg.default_tau) for r in res)
            if x is not None
        ]
        abl_doc[name] = {
            "availability": i.availability,
            "misleading": i.misleading,
            "wrong_floor": i.wrong_floor,
            "median_ttc_s": statistics.median(ttc) if ttc else None,
        }
        abl_rows.append(
            [
                name,
                pct(i.availability),
                pct(i.misleading, 2),
                pct(i.wrong_floor, 2),
                f"{statistics.median(ttc):.1f}" if ttc else "n/a",
            ]
        )
    rep.add(
        "## E-02-03: Cue ablations (worst case)",
        "",
        f"At tau = {cfg.default_tau}, on the same {cfg.n_test} test sessions.",
        "",
    )
    rep.table(
        ["condition", "availability", "misleading", "wrong floor", "median TTC (s)"],
        abl_rows,
    )
    record(
        "E-02-03",
        {"sim": sim, "eval": cfg, "belief": base},
        abl_doc,
        {"data": "simulated", "building": "pj_sim_worst"},
    )

    # E-02-04: Learn-then-Test certification of tau_commit.
    ltt_doc = {}
    rep.add(
        "## E-02-04: Certifying the commit threshold (Learn-then-Test)",
        "",
        f"Calibration: {cfg.n_cal} fresh sessions per case. Target: misleading-information rate at most "
        f"{pct(cfg.alpha, 0)} with probability at least {1 - cfg.delta:.2f} (per-session losses, "
        "Hoeffding-Bentkus p-values, fixed-sequence testing from the most conservative tau down). The "
        "smallest certified tau is then checked on the test sessions of E-02-02.",
        "",
    )
    rows = []
    # The calibration sessions also fit the floor temperature of E-02-07.
    floor_cal = {}
    for case in tests:
        calib = runs.generate(worlds[case], sim, cfg.n_cal, cfg.seed_cal)
        cal_res = _replay(case, calib, base)
        floor_cal[case] = metrics.floor_samples(cal_res, list(worlds[case].floors))
        certified, pvals = metrics.certify_tau(cal_res, cfg.taus, cfg.alpha, cfg.delta)
        tau_star = min(certified) if certified else None
        fresh = (
            metrics.integrity(results[case]["full"], tau_star)
            if tau_star is not None
            else None
        )
        ltt_doc[case] = {
            "certified": certified,
            "tau_star": tau_star,
            "pvalues": {
                str(t): float(p)
                for t, p in zip(sorted(cfg.taus, reverse=True), pvals, strict=True)
            },
            "fresh": vars(fresh) if fresh else None,
        }
        rows.append(
            [
                case,
                tau_star if tau_star is not None else "none",
                pct(fresh.misleading, 2) if fresh else "n/a",
                f"{pct(fresh.misleading_ci[1], 2)}" if fresh else "n/a",
                pct(fresh.availability) if fresh else "n/a",
            ]
        )
    rep.table(
        [
            "case",
            "certified tau",
            "misleading on fresh sessions",
            "upper 95% bound",
            "availability",
        ],
        rows,
    )
    record(
        "E-02-04",
        {"sim": sim, "eval": cfg, "belief": base},
        ltt_doc,
        {"data": "simulated"},
    )
    # Closed-loop runs use the operating threshold: a certified tau with very low
    # availability would leave nothing to compare.
    tau_star = cfg.default_tau

    # E-02-05: prompts against passive and random, closed loop.
    rep.add(
        "## E-02-05: Camera prompts, closed loop (worst case)",
        "",
        f"{cfg.n_closed_loop} scenarios, each run three times with the same seed: the simulated user "
        "follows the engine's information-gain prompts, turns to a random direction from the same "
        "action set when prompted, or ignores prompts (passive). The engine commits at the operating "
        f"tau = {tau_star}. Run with Wi-Fi evidence off (camera and text only) and on.",
        "",
    )
    rng = np.random.default_rng(cfg.seed_closed_loop)
    scenarios = [
        make_scenario(worlds["worst"], rng, sim, i) for i in range(cfg.n_closed_loop)
    ]
    cl_doc: dict[str, dict] = {}
    rows = []
    ttc_by: dict[tuple[str, str], list[float]] = {}
    for wifi_name, beta_wifi in (("Wi-Fi off", 0.0), ("Wi-Fi on", 1.0)):
        belief = base.model_copy(
            update={
                "fusion": FusionConfig(beta_wifi=beta_wifi),
                "commit": CommitConfig(min_weight=tau_star),
            }
        )
        for policy in ("engine", "random", "passive"):
            with Engine(
                _bundle("worst"), {"belief": belief.model_dump(mode="json")}
            ) as eng:
                res = [
                    runs.run_closed_loop(
                        eng,
                        worlds["worst"],
                        sc,
                        sim,
                        cfg.seed_closed_loop * 1000 + i,
                        policy,
                    )
                    for i, sc in enumerate(scenarios)
                ]
            ttc = [metrics.time_to_correct_commit(r, 0.0) for r in res]
            got = [x for x in ttc if x is not None]
            within = sum(
                x is not None and x <= cfg.success_window_s for x in ttc
            ) / len(ttc)
            integ = metrics.integrity(res, 0.0)
            med, lo, hi = _median_ci(got, cfg)
            prompts = float(np.mean([r.prompts for r in res]))
            ttc_by[(wifi_name, policy)] = [
                x if x is not None else float("inf") for x in ttc
            ]
            cl_doc[f"{wifi_name}/{policy}"] = {
                "median_ttc_s": med,
                "ci": [lo, hi],
                "success_within_s": within,
                "misleading": integ.misleading,
                "availability": integ.availability,
                "mean_prompts": prompts,
            }
            label = {
                "engine": "IG prompts",
                "random": "random prompts",
                "passive": "passive",
            }[policy]
            rows.append(
                [
                    wifi_name,
                    label,
                    f"{med:.1f} ({lo:.1f} to {hi:.1f})",
                    pct(within),
                    f"{prompts:.1f}",
                    pct(integ.misleading, 2),
                    pct(integ.availability),
                ]
            )
    rep.table(
        [
            "Wi-Fi",
            "condition",
            "median TTC, s (95% CI)",
            f"correct commit within {cfg.success_window_s:.0f} s",
            "prompts issued",
            "misleading",
            "availability",
        ],
        rows,
    )
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), layout="constrained", sharey=True)
    for ax, wifi_name in zip(axes, ("Wi-Fi off", "Wi-Fi on"), strict=True):
        for policy, label in (
            ("engine", "IG prompts"),
            ("random", "random prompts"),
            ("passive", "passive"),
        ):
            xs = np.sort(ttc_by[(wifi_name, policy)])
            ys = np.arange(1, len(xs) + 1) / len(xs)
            ax.step(np.minimum(xs, 120.0), ys, where="post", label=label)
        ax.set_xlabel("time to correct commit (s)")
        ax.set_xlim(0, 120)
        ax.set_title(wifi_name)
    axes[0].set_ylabel("share of sessions")
    axes[0].legend(fontsize=8)
    fig.savefig(figs / "step02_prompts.png", dpi=110)
    plt.close(fig)
    rep.add(
        "![Time to correct commit by prompt policy](figures/step02_prompts.png)", ""
    )
    record(
        "E-02-05",
        {"sim": sim, "eval": cfg, "belief": base},
        cl_doc,
        {"data": "simulated", "tau": tau_star},
    )

    # E-02-06: robust-prefix availability.
    with Engine(
        _bundle("worst"), _belief(base, min_weight=tau_star), prompts=False
    ) as eng:
        res = [
            runs.run_open_loop(eng, events, sc.session_id)
            for sc, events, _ in tests["worst"]
        ]
    unc = [
        t
        for r in res
        for t in r.ticks
        if not t.committed and t.action is not None and t.state != "LOCATING"
    ]
    robust = sum(t.action == "ROBUST_GUIDE" for t in unc)
    share = robust / len(unc) if unc else 0.0
    record(
        "E-02-06",
        {"sim": sim, "eval": cfg, "belief": base},
        {"uncommitted_ticks": len(unc), "robust_guide_ticks": robust, "share": share},
        {"data": "simulated"},
    )
    rep.add(
        "## E-02-06: Robust-prefix availability (worst case)",
        "",
        f"With prompts off, of {len(unc)} ticks where the belief exists but is not committed, "
        f"{pct(share)} carry a usable common prefix (at least 4 m that is right on every live "
        "hypothesis), so the user can keep walking while the belief resolves.",
        "",
    )

    # E-02-07: calibration of the fused floor posterior (docs/07 §3.4d).
    rep.add(
        "## E-02-07: Is the floor posterior calibrated?",
        "",
        "The floor posterior is the sum of hypothesis weights per floor. Its top-label "
        "reliability (the largest floor probability against whether that floor is the true "
        "one) is measured on every tick with a belief in the test sessions of E-02-02. A floor "
        "temperature in the form the engine applies (`FusionConfig.floor_temperature`: weights "
        "to the power 1/T) is fitted on the calibration sessions of E-02-04 by log loss and "
        "checked on the test sessions. The engine keeps T = 1 until field data (S11.4).",
        "",
    )
    fc_doc = {}
    rows = []
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), layout="constrained", sharey=True)
    for ax, case in zip(axes, tests, strict=True):
        floors = list(worlds[case].floors)
        comps, labels = metrics.floor_samples(results[case]["full"], floors)
        t_fit = metrics.fit_floor_temperature(*floor_cal[case], floors)
        before = metrics.floor_reliability(comps, labels, floors, 1.0)
        after = metrics.floor_reliability(comps, labels, floors, t_fit)
        fc_doc[case] = {
            "test_ticks": len(labels),
            "calibration_ticks": len(floor_cal[case][1]),
            "temperature": t_fit,
            "ece_t1": before.ece,
            "ece_fitted": after.ece,
            "log_loss_t1": metrics.floor_nll(comps, labels, floors, 1.0),
            "log_loss_fitted": metrics.floor_nll(comps, labels, floors, t_fit),
            "reliability_t1": {
                "confidence": before.confidence.tolist(),
                "frequency": before.frequency.tolist(),
                "count": before.count.tolist(),
            },
        }
        rows.append(
            [
                case,
                len(labels),
                f"{before.ece:.3f}",
                f"{t_fit:.2f}",
                f"{after.ece:.3f}",
            ]
        )
        for curve, label in ((before, "T = 1"), (after, f"T = {t_fit:.2f}")):
            used = curve.count > 0
            ax.plot(
                curve.confidence[used], curve.frequency[used], marker="o", label=label
            )
        ax.plot([0, 1], [0, 1], color="0.7", linestyle=":")
        ax.set_xlabel("largest floor probability")
        ax.set_title(f"{case} case")
    axes[0].set_ylabel("share on the true floor")
    axes[0].legend(fontsize=8)
    fig.savefig(figs / "step02_floor_calibration.png", dpi=110)
    plt.close(fig)
    rep.table(
        ["case", "test ticks", "ECE at T = 1", "fitted T", "ECE at fitted T"], rows
    )
    rep.add(
        "![Floor posterior reliability](figures/step02_floor_calibration.png)",
        "",
        f"*Run time: {time.time() - started:.0f} s on the development laptop.*",
        "",
    )
    record(
        "E-02-07",
        {"sim": sim, "eval": cfg, "belief": base},
        fc_doc,
        {"data": "simulated", "buildings": ["pj_sim_worst", "pj_sim_mild"]},
    )
    (report_dir / "step02.md").write_text("\n".join(rep.lines), encoding="utf-8")
    shutil.copy(report_dir / "step02.md", experiment_dir("E-02-07") / "step02.md")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    parser.add_argument(
        "--quick", action="store_true", help="few sessions, for a smoke test"
    )
    args = parser.parse_args()
    cfg = Step2Config()
    if args.quick:
        cfg = cfg.model_copy(
            update={"n_train": 10, "n_cal": 15, "n_test": 15, "n_closed_loop": 6}
        )
    run(cfg, args.report_dir)


if __name__ == "__main__":
    main()
