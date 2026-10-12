"""E-05-04: why the fresh need calibrator lowers AUROC on the server model.

Run from ``server/`` on the GPU server, like E-05-03:
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.step5_calib

Serves the resident checkpoint (D-0086) on the need set of D-0084 and keeps
every pair's features. A monotone map of one score cannot change AUROC, so
the checks separate the possible causes:
1. A logistic map of the model log-odds alone must reproduce the raw AUROC
   (a bug check of the features and labels).
2. Raw against calibrated AUROC within the pairs found by name and the pairs
   found by meaning, which get separate logistic models (``ScoreCalibrator``).
3. The same calibrator fitted on the test needs themselves: if the drop stays,
   it comes from the feature mix, not from the phrasing shift.
4. How many pairs sit at the clipped P(Yes), where only the other features
   can order them.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from beliefnav_core.calibration import LogisticCalibrator, metrics
from beliefnav_core.config import NeedConfig
from beliefnav_core.config.base import Config
from beliefnav_core.paths import repo_root
from beliefnav_eval.reporting import Report, experiment_dir, record
from beliefnav_eval.step3_llm import auroc
from beliefnav_eval.step5_vlm import (
    CHECKPOINTS,
    GpuSampler,
    NeedSetConfig,
    Step5VlmConfig,
    VllmServer,
    need_set,
    score_set,
    snapshot,
)
from beliefnav_need.calibrate import EPS, ScoreCalibrator
from beliefnav_need.cards import cards
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.fit import labels
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.retrieval import Retriever
from beliefnav_need.vllm import VllmModel, VllmModelConfig
from beliefnav_sim import need_world as nw


class Step5CalibConfig(Config):
    checkpoint: str = "vl-fp8"
    # P(Yes) within this of 0 or 1 counts as saturated.
    saturated: float = 1e-4
    tiny_eps: float = 1e-15


def pairs(
    pipe: NeedPipeline, needs: list[nw.Need]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Features, labels and the unclipped P(Yes) of every pair."""
    xs, ys, ss = [], [], []
    for n in needs:
        raw = pipe.raw(n.text)
        xs.append(pipe.features(raw))
        ys.append(labels(pipe, raw, n.relevant))
        ss.append(raw.s)
    return np.vstack(xs), np.concatenate(ys), np.concatenate(ss)


def collect(cfg: Step5CalibConfig, vcfg: Step5VlmConfig, out_dir: Path) -> dict:
    ck = next(c for c in CHECKPOINTS if c.key == cfg.checkpoint)
    train, test = need_set(NeedSetConfig())
    world = nw.build()
    places = cards(world.scene)
    path = snapshot(ck.repo, ck.revision)
    server = VllmServer(path, ck, vcfg, out_dir / f"vllm-{ck.key}.log")
    try:
        with GpuSampler():
            server.wait_ready()
            model = VllmModel(
                VllmModelConfig(
                    base_url=server.url, checkpoint=ck.repo, revision=path.name
                )
            )
            pipe = NeedPipeline(
                world.scene,
                world.timetables,
                model,
                Retriever(places, HashingEmbedder(), NeedConfig()),
                NeedConfig(),
            )
            score_set(pipe, train + test, vcfg)
    finally:
        server.stop()
    xtr, ytr, str_ = pairs(pipe, train)
    xte, yte, ste = pairs(pipe, test)
    d = {"xtr": xtr, "ytr": ytr, "xte": xte, "yte": yte, "str": str_, "ste": ste}
    np.savez(out_dir / "pairs.npz", **d)
    return d


def analyse(d: dict, cfg: Step5CalibConfig) -> dict:
    xtr, ytr, xte, yte = d["xtr"], d["ytr"], d["xte"], d["yte"]
    ytr_f, yte_f = ytr.astype(np.float64), yte.astype(np.float64)
    p_raw = 1.0 / (1.0 + np.exp(-xte[:, 0]))
    res: dict = {"pairs_test": int(yte.size), "positives_test": int(yte.sum())}
    res["auroc_raw"] = auroc(p_raw, yte)
    res["ece_raw"] = metrics.ece(p_raw, yte_f)
    # The same P(Yes) before the clip at EPS in ``calibrate.features``.
    res["auroc_unclipped"] = auroc(d["ste"], yte)
    res["unclipped_min_gap_to_1"] = float(np.min(1.0 - d["ste"][d["ste"] < 1.0]))
    res["exactly_one_share"] = float(np.mean(d["ste"] >= 1.0))
    # A much smaller clip keeps the order; refit the log-odds-only map on it.
    tiny = cfg.tiny_eps
    lo_tr = np.log(
        np.clip(d["str"], tiny, 1 - tiny) / (1 - np.clip(d["str"], tiny, 1 - tiny))
    )
    lo_te = np.log(
        np.clip(d["ste"], tiny, 1 - tiny) / (1 - np.clip(d["ste"], tiny, 1 - tiny))
    )
    small = LogisticCalibrator.fit(lo_tr[:, None], ytr_f)
    p_small = small.predict(lo_te[:, None])
    res["logit_only_small_clip"] = {
        "eps": tiny,
        "auroc_of_logodds": auroc(lo_te, yte),
        "auroc": auroc(p_small, yte),
        "ece": metrics.ece(p_small, yte_f),
    }

    # 1. Logit only: a monotone map, so AUROC must equal the raw one.
    lo = LogisticCalibrator.fit(xtr[:, [0]], ytr_f)
    p_lo = lo.predict(xte[:, [0]])
    res["logit_only"] = {
        "auroc": auroc(p_lo, yte),
        "ece": metrics.ece(p_lo, yte_f),
        "same_as_raw": bool(abs(auroc(p_lo, yte) - res["auroc_raw"]) < 1e-9),
    }

    # 2. The fused calibrator, pooled and by group.
    cal = ScoreCalibrator.fit(xtr, ytr_f)
    p_cal = cal.predict(xte)
    named = xte[:, 3] > 0.0
    res["fused"] = {"auroc": auroc(p_cal, yte), "ece": metrics.ece(p_cal, yte_f)}
    res["by_group"] = {}
    for name, m in (("named", named), ("by_meaning", ~named)):
        res["by_group"][name] = {
            "pairs": int(m.sum()),
            "positive_share": float(yte[m].mean()) if m.any() else None,
            "auroc_raw": auroc(p_raw[m], yte[m]),
            "auroc_fused": auroc(p_cal[m], yte[m]),
            "mean_raw": float(p_raw[m].mean()),
            "mean_fused": float(p_cal[m].mean()),
        }
    # Pooled AUROC with each group's own order kept but the groups' levels
    # from the fused model: if this is close to fused, the drop comes from
    # how the two models place the groups against each other.
    res["coefficients"] = cal.to_dict()

    # 3. Fitted on the test needs themselves (in-sample).
    cal_in = ScoreCalibrator.fit(xte, yte_f)
    p_in = cal_in.predict(xte)
    res["fused_in_sample"] = {
        "auroc": auroc(p_in, yte),
        "ece": metrics.ece(p_in, yte_f),
    }

    # 4. Saturation and ties.
    eps = cfg.saturated
    res["saturated_share"] = float(np.mean((p_raw > 1 - eps) | (p_raw < eps)))
    res["saturated_high"] = {
        "pairs": int(np.sum(p_raw > 1 - eps)),
        "positive_share": float(yte[p_raw > 1 - eps].mean())
        if np.any(p_raw > 1 - eps)
        else None,
    }
    res["clip_logit"] = float(np.log((1 - EPS) / EPS))
    res["at_clip_share"] = float(np.mean(np.abs(xte[:, 0]) >= res["clip_logit"] - 1e-6))
    return res


def run(cfg: Step5CalibConfig, report_dir: Path, reuse: bool) -> dict:
    vcfg = Step5VlmConfig()
    out_dir = experiment_dir("E-05-04") / "logs"
    out_dir.mkdir(parents=True, exist_ok=True)
    cached = out_dir / "pairs.npz"
    if reuse and cached.exists():
        d = dict(np.load(cached))
    else:
        d = collect(cfg, vcfg, out_dir)
    res = analyse(d, cfg)
    record(
        "E-05-04",
        {"step5_calib": cfg, "step5_vlm": vcfg, "need_set": NeedSetConfig()},
        res,
        {"data": "the need set of D-0084, served by the resident checkpoint"},
    )
    rep = Report()
    rep.add(
        "## E-05-04 Why the fused need calibrator lowers AUROC",
        "",
        f"Checkpoint `{cfg.checkpoint}`; {res['pairs_test']} test pairs, "
        f"{res['positives_test']} positive.",
        "",
    )
    g = res["by_group"]
    small = res["logit_only_small_clip"]
    rep.table(
        ["score", "test AUROC", "test ECE"],
        [
            ["raw P(Yes), unclipped", f"{res['auroc_unclipped']:.4f}", ""],
            [
                "raw P(Yes), clipped at 1e-6",
                f"{res['auroc_raw']:.4f}",
                f"{res['ece_raw']:.4f}",
            ],
            [
                f"logistic on log-odds, clip {small['eps']:g}",
                f"{small['auroc']:.4f}",
                f"{small['ece']:.4f}",
            ],
            [
                "logistic on log-odds only, clip 1e-6",
                f"{res['logit_only']['auroc']:.4f}",
                f"{res['logit_only']['ece']:.4f}",
            ],
            [
                "fused calibrator (Step 3 design)",
                f"{res['fused']['auroc']:.4f}",
                f"{res['fused']['ece']:.4f}",
            ],
            [
                "fused, fitted on the test needs",
                f"{res['fused_in_sample']['auroc']:.4f}",
                f"{res['fused_in_sample']['ece']:.4f}",
            ],
        ],
    )
    rep.table(
        ["group", "pairs", "positive share", "AUROC raw", "AUROC fused"],
        [
            [
                k,
                v["pairs"],
                f"{v['positive_share']:.3f}",
                f"{v['auroc_raw']:.4f}",
                f"{v['auroc_fused']:.4f}",
            ]
            for k, v in g.items()
        ],
    )
    rep.add(
        f"Pairs with P(Yes) within {cfg.saturated} of 0 or 1: "
        f"{100 * res['saturated_share']:.1f}%; at the log-odds clip: "
        f"{100 * res['at_clip_share']:.1f}%.",
        "",
    )
    text = "\n".join(rep.lines)
    (report_dir / "step05_calib.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(json.dumps(res, indent=1, default=str)[:4000])
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    parser.add_argument(
        "--reuse", action="store_true", help="analyse the saved pairs again"
    )
    args = parser.parse_args()
    run(Step5CalibConfig(), args.report_dir, args.reuse)


if __name__ == "__main__":
    main()
