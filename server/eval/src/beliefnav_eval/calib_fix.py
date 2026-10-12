"""E-05-07 and E-05-08: the need calibrator before and after the fix of D-0092.

Run from ``server/``:
    uv run python -m beliefnav_eval.calib_fix --part stub          # E-05-07
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.calib_fix --part server          # E-05-08

Two methods on the same pairs:
- *legacy*: the Step 3 calibrator, P(Yes) clipped to [1e-6, 1 - 1e-6] and
  one fused model per group of pairs (``score_feature`` clipped, no selection);
- *new*: the backend's log-odds unclipped, and per group the candidate with
  the lowest held-out log-loss on the training needs (D-0092).

Splits of the needs:
- *exchangeable*: training and test needs drawn at random from all phrasing
  templates, so both sides share a distribution;
- *phrasing*: training needs from templates 0 to 2, test needs from 6 and 7
  (the set of D-0084 for the server);
- *step3* (stub only): the E-03-05 protocol, training templates 0 to 2 and
  the test part of templates 3 to 7, scored through ``pipe.score`` on needs of
  the four need classes; with the legacy method it must reproduce E-03-05.

The stub part uses the Step 3 need set; the server part uses the live vLLM
service (``beliefnav-vllm``) and the need set of D-0084.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from beliefnav_core.calibration import metrics
from beliefnav_core.config import NeedConfig, ScoreFeature
from beliefnav_core.config.base import Config
from beliefnav_core.paths import repo_root
from beliefnav_eval.reporting import Report, experiment_dir, record
from beliefnav_eval.step3 import Step3Config
from beliefnav_eval.step3_llm import auroc
from beliefnav_eval.step5_vlm import NeedSetConfig, need_set
from beliefnav_need.calibrate import ScoreCalibrator
from beliefnav_need.cards import cards
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.fit import fit, labels
from beliefnav_need.model import NeedModel
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.retrieval import Retriever
from beliefnav_need.stub import StubModel
from beliefnav_sim import need_world as nw

LEGACY = NeedConfig(
    score_feature=ScoreFeature.CLIPPED_PROBABILITY, calibrator_selection=False
)
NEW = NeedConfig()
METHODS = {"legacy": LEGACY, "new": NEW}


class CalibFixConfig(Config):
    exchangeable_seed: int = 31
    server_train_needs: int = 240
    server_test_needs: int = 240
    reliability_bins: int = 10
    bootstrap: int = 500
    bootstrap_seed: int = 5
    # The server model: the resident checkpoint of D-0086 behind beliefnav-vllm.
    vllm_url: str = "http://127.0.0.1:8001"
    checkpoint: str = "Qwen/Qwen3-VL-8B-Instruct-FP8"
    revision: str = "9cdc6310a8cb770ce18efaf4e9935334512aee45"
    concurrency: int = 8


@dataclass
class Pairs:
    """Feature rows of both methods, labels and need groups of a need list."""

    x_legacy: np.ndarray
    x_new: np.ndarray
    y: np.ndarray
    groups: np.ndarray


def collect(pipes: dict[str, NeedPipeline], needs: list[nw.Need]) -> Pairs:
    xl, xn, ys, gs = [], [], [], []
    for k, n in enumerate(needs):
        raw = pipes["legacy"].raw(n.text)
        xl.append(pipes["legacy"].features(raw))
        xn.append(pipes["new"].features(raw))
        ys.append(labels(pipes["legacy"], raw, n.relevant))
        gs.append(np.full(len(raw.index), k))
    return Pairs(np.vstack(xl), np.vstack(xn), np.concatenate(ys), np.concatenate(gs))


def pipelines(world: nw.NeedWorld, model: NeedModel) -> dict[str, NeedPipeline]:
    """One pipeline per method; they share the cache of raw results, so the
    model scores every need only once."""
    embedder = HashingEmbedder()
    retr = Retriever(cards(world.scene), embedder, NEW)
    out = {
        k: NeedPipeline(world.scene, world.timetables, model, retr, c)
        for k, c in METHODS.items()
    }
    out["new"]._raw = out["legacy"]._raw
    return out


def ece_interval(p, y, groups, cfg: CalibFixConfig) -> tuple[float, float]:
    rng = np.random.default_rng(cfg.bootstrap_seed)
    ids = np.unique(groups)
    rows = [np.flatnonzero(groups == g) for g in ids]
    draws = []
    for _ in range(cfg.bootstrap):
        pick = np.concatenate([rows[i] for i in rng.integers(0, len(ids), len(ids))])
        draws.append(metrics.ece(p[pick], y[pick], cfg.reliability_bins))
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return float(lo), float(hi)


def evaluate(train: Pairs, test: Pairs, cfg: CalibFixConfig) -> dict[str, Any]:
    out: dict[str, Any] = {
        "train_pairs": int(train.y.size),
        "test_pairs": int(test.y.size),
    }
    yf = test.y.astype(np.float64)
    named = test.x_new[:, 3] > 0.0
    raw = test.x_new[:, 0]
    out["auroc_raw_logodds"] = auroc(raw, test.y)
    out["named_pairs"] = int(named.sum())
    out["named_auroc_raw"] = auroc(raw[named], test.y[named]) if named.any() else None
    for method, ncfg in METHODS.items():
        xtr = train.x_legacy if method == "legacy" else train.x_new
        xte = test.x_legacy if method == "legacy" else test.x_new
        cal = ScoreCalibrator.fit(xtr, train.y.astype(np.float64), train.groups, ncfg)
        p = cal.predict(xte)
        curve = metrics.reliability_curve(p, yf, cfg.reliability_bins)
        out[method] = {
            "auroc": auroc(p, test.y),
            "ece": curve.ece,
            "ece_ci95": ece_interval(p, yf, test.groups, cfg),
            "brier": metrics.brier(p, yf),
            "log_loss": metrics.log_loss(p, yf),
            "named_auroc": auroc(p[named], test.y[named]) if named.any() else None,
            "choices": {"other": cal.other_choice, "named": cal.named_choice},
            "selection": cal.selection,
            "curve": {
                "confidence": curve.confidence.tolist(),
                "frequency": curve.frequency.tolist(),
                "count": curve.count.tolist(),
            },
        }
    return out


def step3_reproduction(world, needs, model, cfg: CalibFixConfig) -> dict[str, Any]:
    """E-03-05 as Step 3 ran it, with each method."""
    s3 = Step3Config()
    train = [n for n in needs if n.split == "train"]
    rest = [n for n in needs if n.split != "train"]
    order = np.random.default_rng(s3.seed + 1000).permutation(len(rest))
    k2 = int(s3.cal1_share * len(rest)) + int(s3.cal2_share * len(rest))
    test = [rest[i] for i in order][k2:]
    out = {}
    pipes = pipelines(world, model)
    for method, ncfg in METHODS.items():
        pipe = pipes[method]
        fit(pipe, train, HashingEmbedder())
        s, y = [], []
        for n in test:
            sc = pipe.score(n.text, n.time_local)
            if sc.need_class not in ncfg.need_classes:
                continue
            s.append(sc.s_cal)
            y.append(labels(pipe, sc.raw, n.relevant))
        p, yy = np.concatenate(s), np.concatenate(y).astype(np.float64)
        out[method] = {
            "pairs": int(yy.size),
            "ece": metrics.reliability_curve(p, yy, s3.reliability_bins).ece,
            "auroc": auroc(p, yy.astype(bool)),
            "choices": {
                "other": pipe.calibrator.other_choice,
                "named": pipe.calibrator.named_choice,
            },
        }
    return out


def exchangeable_split(needs, n_train: int, n_test: int, seed: int):
    pick = np.random.default_rng(seed).permutation(len(needs))
    chosen = [needs[i] for i in pick[: n_train + n_test]]
    return chosen[:n_train], chosen[n_train:]


def run_stub(cfg: CalibFixConfig) -> dict[str, Any]:
    s3 = Step3Config()
    world = nw.build()
    needs = nw.generate(world, s3.n_needs, s3.seed)
    model = StubModel()
    res: dict[str, Any] = {"model": model.name, "needs": len(needs)}
    res["step3"] = step3_reproduction(world, needs, model, cfg)
    pipes = pipelines(world, model)
    phr_train = [n for n in needs if n.split == "train"]
    phr_test = [n for n in needs if n.split == "test"]
    ex_train, ex_test = exchangeable_split(
        needs, len(phr_train), len(phr_test), cfg.exchangeable_seed
    )
    for name, (tr, te) in {
        "exchangeable": (ex_train, ex_test),
        "phrasing": (phr_train, phr_test),
    }.items():
        res[name] = evaluate(collect(pipes, tr), collect(pipes, te), cfg)
    return res


def run_server(cfg: CalibFixConfig, out_dir: Path) -> dict[str, Any]:
    from beliefnav_eval.step5_vlm import Step5VlmConfig, score_set
    from beliefnav_need.vllm import VllmModel, VllmModelConfig

    world = nw.build()
    model = VllmModel(
        VllmModelConfig(
            base_url=cfg.vllm_url, checkpoint=cfg.checkpoint, revision=cfg.revision
        )
    )
    set_cfg = NeedSetConfig()
    phr_train, phr_test = need_set(set_cfg)
    pool = nw.generate(world, set_cfg.pool_needs, set_cfg.seed)
    ex_train, ex_test = exchangeable_split(
        pool, cfg.server_train_needs, cfg.server_test_needs, cfg.exchangeable_seed
    )
    pipes = pipelines(world, model)
    every = {n.text: n for n in phr_train + phr_test + ex_train + ex_test}
    score_set(
        pipes["legacy"],
        list(every.values()),
        Step5VlmConfig(need_concurrency=cfg.concurrency),
    )
    res: dict[str, Any] = {"model": model.name}
    saved = {}
    for name, (tr, te) in {
        "exchangeable": (ex_train, ex_test),
        "phrasing": (phr_train, phr_test),
    }.items():
        a, b = collect(pipes, tr), collect(pipes, te)
        res[name] = evaluate(a, b, cfg)
        for side, pr in (("train", a), ("test", b)):
            saved[f"{name}_{side}_x"] = pr.x_new
            saved[f"{name}_{side}_y"] = pr.y
            saved[f"{name}_{side}_g"] = pr.groups
    np.savez_compressed(out_dir / "pairs.npz", **saved)
    return res


def figure(res: dict[str, Any], path: Path, title: str) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.6))
    for ax, split in zip(axes, ("exchangeable", "phrasing"), strict=True):
        ax.plot([0, 1], [0, 1], color="0.6", linewidth=1.0)
        for method, style in (("legacy", "s--"), ("new", "o-")):
            c = res[split][method]["curve"]
            used = np.asarray(c["count"]) > 0
            ax.plot(
                np.asarray(c["confidence"])[used],
                np.asarray(c["frequency"])[used],
                style,
                label=f"{method} (ECE {res[split][method]['ece']:.3f})",
            )
        ax.set_title(f"{title}, {split} split", fontsize=9)
        ax.set_xlabel("predicted probability")
        ax.set_ylabel("observed frequency")
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def report(res: dict[str, Any], exp_id: str, part: str, report_dir: Path) -> str:
    rep = Report()
    rep.add(f"## {exp_id} Need calibrator before and after D-0092 ({part})", "")
    if "step3" in res:
        s = res["step3"]
        rep.add(
            "E-03-05 protocol (training templates 0 to 2, test part of templates 3 to "
            "7, needs of the four need classes): the legacy method must reproduce "
            "E-03-05's ECE of 0.0209.",
            "",
        )
        rep.table(
            ["method", "pairs", "ECE", "AUROC", "choices (other, named)"],
            [
                [m, s[m]["pairs"], f"{s[m]['ece']:.4f}", f"{s[m]['auroc']:.4f}",
                 f"{s[m]['choices']['other']}, {s[m]['choices']['named']}"]
                for m in ("legacy", "new")
            ],
        )  # fmt: skip
    rows = []
    for split in ("exchangeable", "phrasing"):
        r = res[split]
        for m in ("legacy", "new"):
            e = r[m]
            named = "n/a" if e["named_auroc"] is None else f"{e['named_auroc']:.3f}"
            rows.append([
                split, m, f"{e['auroc']:.4f}", f"{e['ece']:.4f}",
                f"{e['ece_ci95'][0]:.3f} to {e['ece_ci95'][1]:.3f}",
                f"{e['brier']:.4f}", f"{e['log_loss']:.4f}", named,
                f"{e['choices']['other']}, {e['choices']['named']}",
            ])  # fmt: skip
    rep.add(
        "All pairs of the test needs (found by meaning and by name). Raw AUROC of the "
        "unclipped log-odds: "
        + "; ".join(
            f"{s} {res[s]['auroc_raw_logodds']:.4f} (name-found "
            f"{_fmt(res[s]['named_auroc_raw'])}, {res[s]['named_pairs']} pairs)"
            for s in ("exchangeable", "phrasing")
        )
        + ".",
        "",
    )
    rep.table(
        ["split", "method", "AUROC", "ECE", "ECE 95% interval", "Brier", "log-loss",
         "name-found AUROC", "choices (other, named)"],
        rows,
    )  # fmt: skip
    fig = f"step05_calib_fix_{part}.png"
    rep.add(f"![Reliability](figures/{fig})", "")
    figure(res, report_dir / "figures" / fig, part)
    text = "\n".join(rep.lines)
    print(text)
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--part", choices=("stub", "server"), required=True)
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    args = parser.parse_args()
    cfg = CalibFixConfig()
    exp_id = "E-05-07" if args.part == "stub" else "E-05-08"
    out_dir = experiment_dir(exp_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "figures").mkdir(parents=True, exist_ok=True)
    res = run_stub(cfg) if args.part == "stub" else run_server(cfg, out_dir)
    record(
        exp_id,
        {"calib_fix": cfg, "legacy": LEGACY, "new": NEW},
        res,
        {
            "data": "simulated need world; "
            + ("stub model" if args.part == "stub" else "the resident server model")
        },
    )
    text = report(res, exp_id, args.part, args.report_dir)
    name = (
        "step05_calib_fix_stub.md"
        if args.part == "stub"
        else "step05_calib_fix_server.md"
    )
    (args.report_dir / name).write_text(text + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k == "step3"}, indent=1))


if __name__ == "__main__":
    main()
