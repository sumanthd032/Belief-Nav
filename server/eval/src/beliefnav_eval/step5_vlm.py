"""E-05-03: the vision-language model on the server (P0.3, D-0016, D-0080).

Run from ``server/`` on the GPU server (the vLLM environment in
``server/vllm-env``, the checkpoints in ``$HF_HOME``):
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.step5_vlm

For each checkpoint the driver starts vLLM capped by
``--gpu-memory-utilization``, runs the checks, and stops it:
1. ``/v1/completions`` returns token log-probs.
2. Image questions (VLMs only): read a door plate, and P(Yes) for a matching
   and a non-matching plate text.
3. Scoring latency of one need against 40 places.
4. The need set fixed below (``NeedSetConfig``), scored through the full need
   pipeline: AUROC of the raw P(Yes) on the test split, and a calibrator fitted
   afresh on the training split (D-0059) with its ECE on the test split.
Then the decision rules, fixed here before any server model was scored:
- 4-bit against FP8 of the VLM (D-0080): the higher test AUROC wins when it
  leads by more than ``precision_tie_auroc``; otherwise the lower GPU memory.
- D-0016: the VLM's text-only AUROC against a same-size text model at the same
  precision (FP8); if the text model leads by more than ``d0016_margin``, the
  text model becomes the resident one. The lead's 95% interval comes from a
  bootstrap over needs.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from beliefnav_core.calibration import metrics
from beliefnav_core.config import NeedConfig
from beliefnav_core.config.base import Config
from beliefnav_core.paths import repo_root
from beliefnav_eval.reporting import Report, record
from beliefnav_eval.step3_llm import auroc
from beliefnav_need.cards import cards
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.fit import fit_calibrator, labels
from beliefnav_need.model import PromptTemplate
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.retrieval import Retriever
from beliefnav_need.vllm import VllmModel, VllmModelConfig, p_yes
from beliefnav_sim import need_world as nw


class NeedSetConfig(Config):
    """The pre-registered need set: synthetic needs of every intent, the
    hashing retriever's top 40 places for each (``NeedConfig.recall_top_n``)."""

    pool_needs: int = 3000
    seed: int = 2026
    train_needs: int = 240
    test_needs: int = 240


class Checkpoint(Config):
    key: str
    repo: str
    revision: str
    vision: bool = True
    precision: str = "fp8"


CHECKPOINTS = (
    Checkpoint(
        key="vl-fp8",
        repo="Qwen/Qwen3-VL-8B-Instruct-FP8",
        revision="9cdc6310a8cb770ce18efaf4e9935334512aee45",
    ),
    Checkpoint(
        key="vl-awq",
        repo="cyankiwi/Qwen3-VL-8B-Instruct-AWQ-4bit",
        revision="87196f7771efdd7022a8d8f094ac6e063bf87f5c",
        precision="awq-4bit",
    ),
    Checkpoint(
        key="text-fp8",
        repo="Qwen/Qwen3-8B-FP8",
        revision="220b46e3b2180893580a4454f21f22d3ebb187d3",
        vision=False,
    ),
)


class Step5VlmConfig(Config):
    vllm_bin: str = str(repo_root() / "server/vllm-env/.venv/bin/vllm")
    port: int = 8001
    # 0.40 leaves no KV cache for the FP8 checkpoint (10.2 GiB of weights);
    # 0.45 leaves about 3.5 GiB (25,700 tokens).
    gpu_memory_utilization: float = 0.45
    max_model_len: int = 4096
    # Images are query crops and door plates; the default limit makes vLLM
    # profile the vision encoder at a far larger size (1,280 tiles of 28 px).
    max_pixels: int = 1003520
    max_num_seqs: int = 64
    start_timeout_s: float = 900.0
    need_concurrency: int = 8
    latency_places: int = 40
    latency_repeats: int = 5
    plate_text: str = "CR 504"
    plate_wrong: str = "CR 506"
    precision_tie_auroc: float = 0.01
    d0016_margin: float = 0.03
    bootstrap: int = 2000
    seed: int = 7


def need_set(cfg: NeedSetConfig) -> tuple[list[nw.Need], list[nw.Need]]:
    needs = nw.generate(nw.build(), cfg.pool_needs, cfg.seed)
    train = [n for n in needs if n.split == "train"][: cfg.train_needs]
    test = [n for n in needs if n.split == "test"][: cfg.test_needs]
    return train, test


def snapshot(repo: str, revision: str) -> Path:
    from huggingface_hub import snapshot_download

    return Path(
        snapshot_download(repo, revision=revision or None, local_files_only=True)
    )


class GpuSampler:
    """Peak used GPU memory from nvidia-smi while vLLM runs in its own process."""

    def __init__(self, period_s: float = 0.5):
        self.period_s = period_s
        self.peak_mib = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            out = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
            )
            if out.returncode == 0:
                self.peak_mib = max(self.peak_mib, int(out.stdout.split()[0]))
            self._stop.wait(self.period_s)

    def __enter__(self) -> GpuSampler:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join()


class VllmServer:
    def __init__(self, path: Path, ck: Checkpoint, cfg: Step5VlmConfig, log: Path):
        self.cfg = cfg
        self.url = f"http://127.0.0.1:{cfg.port}"
        args = [
            cfg.vllm_bin, "serve", str(path),
            "--served-model-name", "need-model",
            "--host", "127.0.0.1",
            "--port", str(cfg.port),
            "--gpu-memory-utilization", str(cfg.gpu_memory_utilization),
            "--max-model-len", str(cfg.max_model_len),
            "--max-num-seqs", str(cfg.max_num_seqs),
            "--max-logprobs", "20",
        ]  # fmt: skip
        if ck.vision:
            args += [
                "--limit-mm-per-prompt",
                json.dumps({"image": 1, "video": 0}),
                "--mm-processor-kwargs",
                json.dumps({"max_pixels": cfg.max_pixels}),
            ]
        self.log_path = log
        self._log = log.open("w")
        # DeepGEMM and the FlashInfer sampler compile kernels at start-up and
        # need a CUDA toolkit, which the server does not have (D-0084).
        env = {
            **os.environ,
            "HF_HUB_OFFLINE": "1",
            "VLLM_USE_DEEP_GEMM": "0",
            "VLLM_USE_FLASHINFER_SAMPLER": "0",
        }
        self.proc = subprocess.Popen(
            args, stdout=self._log, stderr=subprocess.STDOUT, env=env
        )

    def wait_ready(self) -> float:
        t0 = time.time()
        while time.time() - t0 < self.cfg.start_timeout_s:
            if self.proc.poll() is not None:
                raise RuntimeError(f"vLLM exited; see {self.log_path}")
            # /health answers before warm-up ends; the start-up line comes after.
            if "Application startup complete" in self.log_path.read_text():
                with urllib.request.urlopen(f"{self.url}/health", timeout=5):
                    return time.time() - t0
            time.sleep(2)
        raise TimeoutError(f"vLLM did not start; see {self.log_path}")

    def stop(self) -> None:
        self.proc.terminate()
        try:
            self.proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self._log.close()


def plate_png(text: str) -> str:
    import cv2

    img = np.full((240, 640, 3), 235, np.uint8)
    cv2.rectangle(img, (40, 40), (600, 200), (40, 40, 40), 6)
    cv2.putText(
        img, text, (110, 160), cv2.FONT_HERSHEY_SIMPLEX, 3.2, (20, 20, 20), 9,
        cv2.LINE_AA,
    )  # fmt: skip
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return "data:image/png;base64," + base64.b64encode(io.BytesIO(buf).read()).decode()


def check_completions(model: VllmModel) -> dict:
    out = model.post(
        f"{model.cfg.base_url}/v1/completions",
        {
            "model": model.cfg.model,
            "prompt": "The opposite of up is",
            "max_tokens": 1,
            "logprobs": 5,
            "temperature": 0.0,
        },
    )
    lp = out["choices"][0]["logprobs"]
    return {
        "token": lp["tokens"][0],
        "top": lp["top_logprobs"][0],
        "pass": bool(lp["tokens"] and lp["top_logprobs"][0]),
    }


def check_image(model: VllmModel, cfg: Step5VlmConfig) -> dict:
    url = plate_png(cfg.plate_text)

    def ask(question: str, **extra: object) -> dict:
        msg = [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": url}},
                    {"type": "text", "text": question},
                ],
            }
        ]
        return model._chat(msg, **extra)

    t0 = time.time()
    read = ask(
        "What text is on this door plate? Answer with the text only.", max_tokens=16
    )["choices"][0]["message"]["content"]
    read_s = time.time() - t0

    def yes(text: str) -> float:
        out = ask(
            f'Does this door plate read "{text}"? Answer Yes or No.',
            max_tokens=1,
            logprobs=True,
            top_logprobs=20,
        )
        return p_yes(out["choices"][0]["logprobs"]["content"][0]["top_logprobs"])

    p_match, p_other = yes(cfg.plate_text), yes(cfg.plate_wrong)
    want = cfg.plate_text.replace(" ", "").upper()
    return {
        "read": read,
        "read_s": round(read_s, 2),
        "p_yes_match": round(p_match, 3),
        "p_yes_other": round(p_other, 3),
        "pass": want in read.replace(" ", "").upper() and p_match > 0.5 > p_other,
    }


def check_latency(model: VllmModel, places: list, need: str, cfg: Step5VlmConfig):
    times = []
    for _ in range(cfg.latency_repeats):
        t0 = time.time()
        model.score(need, places[: cfg.latency_places])
        times.append(time.time() - t0)
    return {"places": cfg.latency_places, "s_p50": round(float(np.median(times)), 3)}


def score_set(pipe: NeedPipeline, needs: list[nw.Need], cfg: Step5VlmConfig) -> None:
    with ThreadPoolExecutor(cfg.need_concurrency) as pool:
        list(pool.map(lambda n: pipe.raw(n.text), needs))


def per_need(pipe: NeedPipeline, needs: list[nw.Need]):
    out = []
    for n in needs:
        raw = pipe.raw(n.text)
        out.append((raw.s, labels(pipe, raw, n.relevant)))
    return out


def auroc_of(rows) -> float:
    return auroc(
        np.concatenate([s for s, _ in rows]), np.concatenate([y for _, y in rows])
    )


def run_checkpoint(ck: Checkpoint, cfg: Step5VlmConfig, sets, out_dir: Path) -> dict:
    train, test = sets
    need_cfg = NeedConfig()
    world = nw.build()
    places = cards(world.scene)
    path = snapshot(ck.repo, ck.revision)
    server = VllmServer(path, ck, cfg, out_dir / f"vllm-{ck.key}.log")
    res: dict = {"repo": ck.repo, "revision": path.name, "precision": ck.precision}
    try:
        with GpuSampler() as gpu:
            res["start_s"] = round(server.wait_ready(), 1)
            model = VllmModel(
                VllmModelConfig(
                    base_url=server.url, checkpoint=ck.repo, revision=path.name
                )
            )
            res["completions"] = check_completions(model)
            if ck.vision:
                res["image"] = check_image(model, cfg)
            res["latency"] = check_latency(model, places, test[0].text, cfg)
            pipe = NeedPipeline(
                world.scene,
                world.timetables,
                model,
                Retriever(places, HashingEmbedder(), need_cfg),
                need_cfg,
            )
            t0 = time.time()
            score_set(pipe, train + test, cfg)
            res["need_set_s"] = round(time.time() - t0, 1)
        res["peak_gpu_mib"] = gpu.peak_mib
    finally:
        server.stop()
    rows = per_need(pipe, test)
    res["rows"] = rows
    res["auroc_test"] = auroc_of(rows)
    calib = fit_calibrator(pipe, train)
    x = np.vstack([pipe.features(pipe.raw(n.text)) for n in test])
    y = np.concatenate([y for _, y in rows])
    p = calib.predict(x)
    res["calibrated"] = {
        "ece": metrics.ece(p, y),
        "brier": metrics.brier(p, y),
        "auroc": auroc(p, y),
        "calibrator": calib.to_dict(),
    }
    res["pairs_test"] = int(y.size)
    res["empty_expansions"] = float(
        np.mean([not pipe.raw(n.text).expansions for n in train + test])
    )
    return res


def bootstrap_lead(a, b, n: int, seed: int) -> tuple[float, float, float]:
    """AUROC(b) - AUROC(a) on the same needs, with a 95% interval."""
    rng = np.random.default_rng(seed)
    k = len(a)
    lead = auroc_of(b) - auroc_of(a)
    draws = []
    for _ in range(n):
        idx = rng.integers(0, k, k)
        draws.append(auroc_of([b[i] for i in idx]) - auroc_of([a[i] for i in idx]))
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return lead, float(lo), float(hi)


def decide(res: dict, cfg: Step5VlmConfig) -> dict:
    fp8, awq, text = res["vl-fp8"], res["vl-awq"], res["text-fp8"]
    gap = fp8["auroc_test"] - awq["auroc_test"]
    if abs(gap) > cfg.precision_tie_auroc:
        chosen = "vl-fp8" if gap > 0 else "vl-awq"
        why = "higher test AUROC"
    else:
        chosen = min(("vl-fp8", "vl-awq"), key=lambda k: res[k]["peak_gpu_mib"])
        why = f"AUROC within {cfg.precision_tie_auroc}; lower GPU memory"
    lead, lo, hi = bootstrap_lead(fp8["rows"], text["rows"], cfg.bootstrap, cfg.seed)
    return {
        "vlm_precision": {"chosen": chosen, "fp8_minus_awq_auroc": gap, "why": why},
        "d0016": {
            "text_minus_vlm_auroc": lead,
            "ci95": [lo, hi],
            "margin": cfg.d0016_margin,
            "text_model_resident": lead > cfg.d0016_margin,
        },
    }


def run(cfg: Step5VlmConfig, set_cfg: NeedSetConfig, report_dir: Path) -> dict:
    from beliefnav_eval.reporting import experiment_dir

    out_dir = experiment_dir("E-05-03") / "logs"
    out_dir.mkdir(parents=True, exist_ok=True)
    sets = need_set(set_cfg)
    res: dict = {}
    for ck in CHECKPOINTS:
        res[ck.key] = run_checkpoint(ck, cfg, sets, out_dir)
        summary = {k: v for k, v in res[ck.key].items() if k not in ("rows",)}
        print(ck.key, json.dumps(summary, default=str)[:1500], flush=True)
    res["decision"] = decide(res, cfg)
    for ck in CHECKPOINTS:
        res[ck.key].pop("rows")
    record(
        "E-05-03",
        {"step5_vlm": cfg, "need_set": set_cfg, "need": NeedConfig()},
        res,
        {
            "data": "synthetic needs (need world), synthetic door plates",
            "checkpoints": [c.model_dump() for c in CHECKPOINTS],
            "prompt_templates": {
                n: PromptTemplate.load(n).sha256 for n in ("score", "expand")
            },
        },
    )
    report(res, cfg, set_cfg, report_dir)
    return res


def report(res: dict, cfg: Step5VlmConfig, set_cfg: NeedSetConfig, report_dir: Path):
    keys = [c.key for c in CHECKPOINTS]
    rep = Report()
    rep.add(
        "## E-05-03 Vision-language model on the server (P0.3)",
        "",
        f"vLLM with `--gpu-memory-utilization {cfg.gpu_memory_utilization}`, "
        f"`--max-model-len {cfg.max_model_len}`. Need set: {set_cfg.train_needs} "
        f"training and {set_cfg.test_needs} test needs (seed {set_cfg.seed}), the "
        "hashing retriever's top 40 places each, prompt templates v1.",
        "",
    )

    def row(name, f):
        return [name, *[f(res[k]) for k in keys]]

    rep.table(
        ["measure", *keys],
        [
            row("checkpoint", lambda r: f"`{r['repo']}`"),
            row("start-up, s", lambda r: r["start_s"]),
            row("peak GPU memory, MiB", lambda r: r["peak_gpu_mib"]),
            row("completions log-probs", lambda r: r["completions"]["pass"]),
            row(
                "door plate read",
                lambda r: f"{r['image']['read']!r}" if "image" in r else "n/a",
            ),
            row(
                "P(Yes) matching / other plate",
                lambda r: (
                    f"{r['image']['p_yes_match']} / {r['image']['p_yes_other']}"
                    if "image" in r
                    else "n/a"
                ),
            ),
            row("40 places scored, s (median)", lambda r: r["latency"]["s_p50"]),
            row("need set scored, s", lambda r: r["need_set_s"]),
            row("test AUROC, raw P(Yes)", lambda r: f"{r['auroc_test']:.3f}"),
            row("test AUROC, calibrated", lambda r: f"{r['calibrated']['auroc']:.3f}"),
            row("test ECE, calibrated", lambda r: f"{r['calibrated']['ece']:.4f}"),
            row("empty expansions", lambda r: f"{100 * r['empty_expansions']:.1f}%"),
        ],
    )
    d = res["decision"]
    lead = d["d0016"]
    rep.add(
        f"Precision (D-0080): **{d['vlm_precision']['chosen']}** "
        f"({d['vlm_precision']['why']}; FP8 minus 4-bit AUROC "
        f"{d['vlm_precision']['fp8_minus_awq_auroc']:+.3f}).",
        "",
        f"D-0016: text model minus VLM AUROC {lead['text_minus_vlm_auroc']:+.3f} "
        f"(95% interval {lead['ci95'][0]:+.3f} to {lead['ci95'][1]:+.3f}, margin "
        f"{lead['margin']}): text model resident: **{lead['text_model_resident']}**.",
        "",
    )
    text = "\n".join(rep.lines)
    (report_dir / "step05_vlm.md").write_text(text + "\n", encoding="utf-8")
    print(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    args = parser.parse_args()
    run(Step5VlmConfig(), NeedSetConfig(), args.report_dir)


if __name__ == "__main__":
    main()
