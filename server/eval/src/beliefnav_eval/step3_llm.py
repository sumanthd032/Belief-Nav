"""E-03-06: the need pipeline with small open models on the laptop CPU.

Run from ``server/`` (needs the ``llm`` group and the models in ``$HF_HOME``):
    uv run --group llm python -m beliefnav_eval.step3_llm

A small check of the machinery with real models, not a model choice (that is
made on the server in Step 5): ranking quality of P(Yes) against the stub on
the same (need, place) pairs, recall of the embedders, and CPU latency.
"""

from __future__ import annotations

import argparse
import hashlib
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from beliefnav_core.config import NeedConfig
from beliefnav_core.config.base import Config
from beliefnav_core.paths import repo_root
from beliefnav_eval.reporting import Report, pct, record
from beliefnav_need.cards import cards
from beliefnav_need.embed import HashingEmbedder, HfEmbedder, HfEmbedderConfig
from beliefnav_need.hf import HfModel, HfModelConfig
from beliefnav_need.model import PromptTemplate
from beliefnav_need.retrieval import Retriever
from beliefnav_need.stub import StubModel
from beliefnav_sim import need_world as nw


class Step3LlmConfig(Config):
    n_needs: int = 36
    top_k: int = 10
    pool_needs: int = 3000
    seed: int = 2026
    threads: int = 4


def auroc(scores: np.ndarray, labels: np.ndarray) -> float:
    """Mann-Whitney estimate of P(score of a positive > score of a negative)."""
    pos, neg = scores[labels], scores[~labels]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    greater = (pos[:, None] > neg[None, :]).mean()
    ties = (pos[:, None] == neg[None, :]).mean()
    return float(greater + 0.5 * ties)


def weights_sha256(model_id: str, revision: str) -> dict[str, str]:
    """sha256 of the cached ``model.safetensors`` at the pinned revision."""
    from huggingface_hub import try_to_load_from_cache

    path = try_to_load_from_cache(model_id, "model.safetensors", revision=revision)
    if not isinstance(path, str):
        raise FileNotFoundError(f"{model_id}@{revision} is not in the cache")
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return {"model.safetensors": h.hexdigest()}


def sample(needs: list[nw.Need], cfg: Step3LlmConfig) -> list[nw.Need]:
    by = defaultdict(list)
    for n in needs:
        if n.split == "test" and n.satisfying and n.intent != "named_place":
            by[n.intent].append(n)
    per = int(np.ceil(cfg.n_needs / len(by)))
    return [n for intent in sorted(by) for n in by[intent][:per]][: cfg.n_needs]


def run(cfg: Step3LlmConfig, report_dir: Path) -> None:
    need_cfg = NeedConfig()
    world = nw.build()
    chosen = sample(nw.generate(world, cfg.pool_needs, cfg.seed), cfg)
    places = cards(world.scene)
    llm_cfg = HfModelConfig(threads=cfg.threads)
    emb_cfg = HfEmbedderConfig(threads=cfg.threads)
    # Hash first, so a missing file stops the run before the slow part.
    hashes = {
        llm_cfg.model_id: weights_sha256(llm_cfg.model_id, llm_cfg.revision),
        emb_cfg.model_id: weights_sha256(emb_cfg.model_id, emb_cfg.revision),
    }
    t0 = time.time()
    llm = HfModel(llm_cfg)
    hf_emb = HfEmbedder(emb_cfg)
    load_s = time.time() - t0
    stub = StubModel()
    retr = {
        "hashing": Retriever(places, HashingEmbedder(), need_cfg),
        "e5-small": Retriever(places, hf_emb, need_cfg),
    }
    recall = defaultdict(list)
    s_llm, s_stub, ys, top1_llm, top1_stub = [], [], [], [], []
    t_expand, t_score = [], []
    expansions = {}
    for n in chosen:
        t = time.time()
        exp = llm.expand(n.text)
        t_expand.append(time.time() - t)
        expansions[n.need_id] = exp
        for name, r in retr.items():
            got = {places[int(i)].id for i in r.retrieve(n.text, exp).index}
            recall[name].append(bool(got & set(n.relevant)))
        top = retr["e5-small"].retrieve(n.text, exp).index[: cfg.top_k]
        cands = [places[int(i)] for i in top]
        t = time.time()
        a = llm.score(n.text, cands)
        t_score.append((time.time() - t) / len(cands))
        b = stub.score(n.text, cands)
        y = np.array([c.id in set(n.relevant) for c in cands])
        s_llm.append(a)
        s_stub.append(b)
        ys.append(y)
        if y.any():
            top1_llm.append(bool(y[int(np.argmax(a))]))
            top1_stub.append(bool(y[int(np.argmax(b))]))
    y_all = np.concatenate(ys)
    res = {
        "needs": len(chosen),
        "pairs": int(y_all.size),
        "auroc_llm": auroc(np.concatenate(s_llm), y_all),
        "auroc_stub": auroc(np.concatenate(s_stub), y_all),
        "top1_llm": float(np.mean(top1_llm)),
        "top1_stub": float(np.mean(top1_stub)),
        "recall_at_40": {k: float(np.mean(v)) for k, v in recall.items()},
        "expand_s_p50": float(np.median(t_expand)),
        "score_s_per_place_p50": float(np.median(t_score)),
        "load_s": load_s,
        "empty_expansions": float(np.mean([not e for e in expansions.values()])),
        "examples": {
            n.text: expansions[n.need_id] for n in chosen[:: max(1, len(chosen) // 6)]
        },
    }
    extra = {
        "model": llm.name,
        "embedder": hf_emb.name,
        "weights_sha256": hashes,
        "prompt_templates": {
            n: PromptTemplate.load(n).sha256 for n in ("score", "expand")
        },
        "data": f"synthetic needs, test templates, seed {cfg.seed}",
    }
    record(
        "E-03-06",
        {"step3_llm": cfg, "need": need_cfg, "llm": llm_cfg, "embedder": emb_cfg},
        res,
        extra,
    )
    rep = Report()
    per_need_s = (
        res["expand_s_p50"] + need_cfg.recall_top_n * res["score_s_per_place_p50"]
    )
    rep.add(
        "## E-03-06 Small open models on the laptop CPU",
        "",
        f"{res['needs']} test-template needs (every intent), {cfg.top_k} candidates each "
        f"from the E5 retriever ({res['pairs']} pairs), model `{llm_cfg.model_id}` in "
        f"float32 on {cfg.threads} CPU threads, prompt templates v1. A check of the "
        "machinery, not a model choice.",
        "",
    )
    rep.table(
        ["measure", "Qwen2.5-0.5B-Instruct", "stub"],
        [
            [
                "AUROC of P(Yes), relevant against not",
                f"{res['auroc_llm']:.3f}",
                f"{res['auroc_stub']:.3f}",
            ],
            ["top candidate relevant", pct(res["top1_llm"]), pct(res["top1_stub"])],
        ],
    )
    rep.table(
        ["measure", "value"],
        [
            ["recall at 40, E5 small", pct(res["recall_at_40"]["e5-small"])],
            ["recall at 40, feature hashing", pct(res["recall_at_40"]["hashing"])],
            ["expansion, median s", f"{res['expand_s_p50']:.2f}"],
            ["scoring, median s per place", f"{res['score_s_per_place_p50']:.3f}"],
            ["one need with 40 places, estimated s", f"{per_need_s:.1f}"],
            ["needs with an empty expansion", pct(res["empty_expansions"])],
        ],
    )
    text = "\n".join(rep.lines)
    (report_dir / "step03_llm.md").write_text(text + "\n", encoding="utf-8")
    print(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    args = parser.parse_args()
    run(Step3LlmConfig(), args.report_dir)


if __name__ == "__main__":
    main()
