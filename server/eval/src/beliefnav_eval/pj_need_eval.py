"""The need service on the PJ map, measured on the drafted needs (S12.3 P7.3,
S12.4 P7.4; D-0203).

The pipeline runs as the server builds it (resident model, place cards of the
map, the calibrator and classifier fitted on the simulated building, which
see only building-independent features), on the drafts of
``beliefnav_eval.pj_needs``. Reported per split:

- retrieval recall: needs whose intended places reach the candidate list;
- P7.3 AUROC of the calibrated score against "this candidate is an intended
  place" (non-named needs), and the need-class accuracy;
- P7.4 coverage: the share of satisfiable needs whose conformal set holds a
  satisfying place, per need class and alpha, with the thresholds fitted on
  the simulated building (as served) and refitted on the PJ calibration
  split; NFR-COV-01 asks for [1 - alpha - 0.02, 1 - alpha + 0.05];
- named-place needs: the named room is the set (D-0054);
- needs with no place in the building: how often the service still offers
  a set, and its size.

The drafts are provisional until the team's check (``sheet.csv``).

Run from ``server/`` (vLLM service running):
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.pj_need_eval --bundle MAP/bundle \\
        --drafts DIR/drafts.jsonl --out DIR
"""

from __future__ import annotations

import argparse
import json
import pickle
from datetime import datetime
from pathlib import Path

import numpy as np

from beliefnav_core.config import Config, NeedConfig
from beliefnav_core.schemas import maps as m
from beliefnav_eval.step3_llm import auroc as roc_auc
from beliefnav_need.cards import cards
from beliefnav_need.distances import Distances
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.fit import labels
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.retrieval import Retriever
from beliefnav_need.search import CalItem, build_problem, choose_set, fit_thresholds


class PjNeedEvalConfig(Config):
    alphas: tuple[float, ...] = (0.05, 0.1, 0.2)
    lam: float = 0.5  # as served (ServeConfig.lam)
    # NFR-COV-01 band around 1 - alpha.
    band_low: float = 0.02
    band_high: float = 0.05
    help_desk: str = "s_room_iseofficeugandpg"


def load_fitted(path: Path):
    with path.open("rb") as fh:
        return pickle.load(fh)


def pipeline(bundle: Path, model, fitted_path: Path, need_cfg: NeedConfig):
    scene = m.SceneGraph.model_validate_json((bundle / "scene_graph.json").read_text())
    nav = m.NavGraph.model_validate_json((bundle / "nav_graph.json").read_text())
    pipe = NeedPipeline(
        scene,
        {},
        model,
        Retriever(cards(scene), HashingEmbedder(), need_cfg),
        need_cfg,
    )
    pipe.calibrator, pipe.classifier, fitted = load_fitted(fitted_path)
    return pipe, nav, fitted


def items(pipe, nav, drafts, help_desk, need_cfg) -> list[tuple[dict, CalItem]]:
    dist = Distances(nav, step_free=False)
    help_nav = pipe.nodes[help_desk].nav_node
    out = []
    for d in drafts:
        sc = pipe.score(d["text"], datetime.fromisoformat(d["time_local"]))
        prob = build_problem(
            pipe, sc, dist, [(d["start_node"], 1.0)], help_nav, need_cfg
        )
        sat = labels(pipe, sc.raw, d["satisfying"])
        out.append((d, CalItem(prob, sat, bool(d["satisfying"]))))
    return out


def auroc(rows: list[tuple[dict, CalItem]], pipe) -> dict:
    s, y = [], []
    for d, it in rows:
        if d["need_class"] == "named_place" or not d["relevant"]:
            continue
        sc = it.problem.scored
        s += sc.s_cal.tolist()
        y += labels(pipe, sc.raw, d["relevant"]).tolist()
    ok = len(set(y)) == 2
    return {
        "pairs": len(y),
        "positives": int(sum(y)),
        "auroc": float(roc_auc(np.array(s), np.array(y))) if ok else None,
    }


def coverage(rows, th, lam, cfg_need, cfg: PjNeedEvalConfig) -> dict:
    per: dict[str, list] = {}
    for d, it in rows:
        if it.problem.exclusive or not it.satisfiable:
            continue
        members = choose_set(it.problem, th, lam, cfg_need)
        hit = bool(it.satisfies[members].any()) if len(members) else False
        per.setdefault(d["need_class"], []).append((hit, len(members)))
    out = {}
    target = 1.0 - th.alpha
    for c, v in sorted(per.items()):
        cov = float(np.mean([h for h, _ in v]))
        out[c] = {
            "n": len(v),
            "coverage": cov,
            "in_band": target - cfg.band_low <= cov <= target + cfg.band_high,
            "mean_set": float(np.mean([s for _, s in v])),
        }
    allv = [x for v in per.values() for x in v]
    out["all"] = {
        "n": len(allv),
        "coverage": float(np.mean([h for h, _ in allv])) if allv else None,
        "mean_set": float(np.mean([s for _, s in allv])) if allv else None,
    }
    return out


def summary(rows, pipe, fitted, refit, cfg_need, cfg) -> dict:
    retrieved = [
        bool(labels(pipe, it.problem.scored.raw, d["relevant"]).any())
        for d, it in rows
        if d["relevant"]
    ]
    named = [(d, it) for d, it in rows if d["need_class"] == "named_place"]
    named_ok = [
        it.problem.exclusive
        and any(
            it.problem.places[k].id in d["relevant"] for k in it.problem.named_rooms
        )
        for d, it in named
    ]
    absent = [(d, it) for d, it in rows if not d["relevant"]]
    absent_sets = [
        len(choose_set(it.problem, fitted.thresholds[0.1], fitted.lam, cfg_need))
        for _, it in absent
    ]
    cls = [it.problem.need_class == d["need_class"] for d, it in rows]
    return {
        "needs": len(rows),
        "retrieval_recall": float(np.mean(retrieved)) if retrieved else None,
        "need_class_accuracy": float(np.mean(cls)),
        "p73": auroc(rows, pipe),
        "named": {
            "n": len(named),
            "named_room_found": float(np.mean(named_ok)) if named else None,
        },
        "not_in_building": {
            "n": len(absent),
            "share_with_a_set": float(np.mean([s > 0 for s in absent_sets]))
            if absent
            else None,
            "mean_set": float(np.mean(absent_sets)) if absent else None,
        },
        "p74_served": {
            str(a): coverage(rows, fitted.thresholds[a], fitted.lam, cfg_need, cfg)
            for a in cfg.alphas
        },
        "p74_pj_refit": {
            str(a): coverage(rows, refit[a], cfg.lam, cfg_need, cfg) for a in cfg.alphas
        }
        if refit
        else None,
    }


def run(bundle: Path, drafts_path: Path, out: Path, fitted_path: Path, exp_id=None):
    from beliefnav_need.vllm import VllmModel, VllmModelConfig

    cfg, need_cfg = PjNeedEvalConfig(), NeedConfig()
    drafts = [json.loads(x) for x in drafts_path.read_text().splitlines() if x.strip()]
    model = VllmModel(VllmModelConfig(timeout_s=180.0))
    pipe, nav, fitted = pipeline(bundle, model, fitted_path, need_cfg)
    rows = items(pipe, nav, drafts, cfg.help_desk, need_cfg)
    cal = [it for d, it in rows if d["split"] == "cal"]
    refit = {a: fit_thresholds(cal, cfg.lam, a, need_cfg) for a in cfg.alphas}
    doc = {
        "config": cfg.model_dump(),
        "bundle": str(bundle),
        "fitted": str(fitted_path),
        "model": model.name,
        "refit_thresholds": {str(a): t.to_dict() for a, t in refit.items()},
        "served_thresholds": {
            str(a): t.to_dict() for a, t in fitted.thresholds.items()
        },
        "dev": summary(
            [r for r in rows if r[0]["split"] == "dev"],
            pipe,
            fitted,
            refit,
            need_cfg,
            cfg,
        ),
        "cal": summary(
            [r for r in rows if r[0]["split"] == "cal"],
            pipe,
            fitted,
            None,
            need_cfg,
            cfg,
        ),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "eval.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                exp_id,
                {"pj_need_eval": cfg, "need": need_cfg, "vllm": model.cfg},
                extra={"bundle": str(bundle), "drafts": str(drafts_path)},
            ),
            out,
        )
    return doc


def write_thresholds(doc: dict, bundle: Path, drafts: Path, exp_id) -> Path:
    """The refitted thresholds as the building's served ones (D-0223)."""
    from beliefnav_api.serve import ServeConfig, thresholds_path

    scene = m.SceneGraph.model_validate_json((bundle / "scene_graph.json").read_text())
    cfg = ServeConfig(need_building=scene.building_id)
    path = thresholds_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = {
        "building_id": scene.building_id,
        "map_version": scene.map_version,
        "exp_id": exp_id,
        "needs": str(drafts),
        "lam": doc["config"]["lam"],
        "thresholds": doc["refit_thresholds"],
    }
    path.write_text(json.dumps(out, indent=1) + "\n")
    return path


def main(argv: list[str] | None = None) -> int:
    from beliefnav_api.serve import ServeConfig, cache_key, data_root

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--drafts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    ap.add_argument(
        "--write-thresholds",
        action="store_true",
        help="serve the thresholds refitted on these needs (D-0223)",
    )
    a = ap.parse_args(argv)
    fitted = (
        data_root()
        / "models/need-fitted"
        / f"{cache_key(ServeConfig(), NeedConfig())}.pkl"
    )
    doc = run(a.bundle, a.drafts, a.out, fitted, a.exp_id)
    if a.write_thresholds:
        print("written", write_thresholds(doc, a.bundle, a.drafts, a.exp_id))
    print(json.dumps(doc["dev"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
