"""Fit the arrival-check verifier on labelled frames (S12.5 P7.5, D-0202).

Reads the capture sessions of the map-maker app's "Verification frames"
panel: each ``VERIFY`` annotation names a place, a question and the true
answer, and the session keeps the frame it was tapped on. Every frame is
shrunk to the phone's query size and scored by the resident model
(``beliefnav_need.vlm_verify.VlmScorer``). Reported with leave-one-session-
out predictions (no frame scores a layer fitted on its own session): AUROC,
ECE, and sensitivity and specificity at ``NeedConfig.verifier_accept``, per
question and pooled. The layers fitted on all frames and the confusion of
the held-out answers go to ``$BELIEFNAV_DATA/models/verifier/current.json``,
which the API serves on its next start (``ServeConfig.verifier_fit``).

Run from ``server/`` (vLLM service running):
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.verify_calib --bundle MAP/bundle \\
        --out DIR SESSION...
"""

from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image

from beliefnav_core import calibration as cal
from beliefnav_core.calibration.calibrators import LogisticCalibrator
from beliefnav_core.config import Config, NeedConfig
from beliefnav_core.schemas import maps as m
from beliefnav_eval.session_fixes import load_session
from beliefnav_eval.step3_llm import auroc
from beliefnav_need.cards import cards
from beliefnav_need.model import PromptTemplate
from beliefnav_need.verify import VerifierCalibration
from beliefnav_need.vlm_verify import VERIFY_TEMPLATE, Platt, VerifierFit, VlmScorer


class VerifyCalibConfig(Config):
    # The frame kept for a tap: the nearest with an image within this time.
    max_frame_gap_s: float = 0.5
    # The phone sends query-sized frames (QueryConfig, 640 px wide).
    width_px: int = 640
    jpeg_quality: int = 90
    # A question needs this many frames with both answers for its own layer.
    min_per_question: int = 30
    ece_bins: int = 10
    version: str = "vlm-verify-v1"


def labelled_frames(sdir: Path, cfg: VerifyCalibConfig) -> list[dict]:
    meta, rows, ann = load_session(sdir)
    with_img = [r for r in rows if r.get("image")]
    ts = np.array([r["t_ns"] for r in with_img], dtype=np.int64)
    out = []
    for a in ann:
        if a.get("kind") != "VERIFY" or a.get("answer") is None or not len(ts):
            continue
        k = int(np.argmin(np.abs(ts - a["t_ns"])))
        if abs(int(ts[k]) - a["t_ns"]) > cfg.max_frame_gap_s * 1e9:
            continue
        out.append(
            {
                "session": meta["session_id"],
                "t_ns": a["t_ns"],
                "place": a["place"],
                "question": a["question"],
                "answer": bool(a["answer"]),
                "image": str(sdir / "images" / with_img[k]["image"]),
            }
        )
    return out


def query_jpeg(path: str, cfg: VerifyCalibConfig) -> bytes:
    img = Image.open(path).convert("RGB")
    h = round(img.height * cfg.width_px / img.width)
    buf = io.BytesIO()
    img.resize((cfg.width_px, h)).save(buf, "JPEG", quality=cfg.jpeg_quality)
    return buf.getvalue()


def platt_of(lo: np.ndarray, y: np.ndarray) -> Platt:
    c = LogisticCalibrator.fit(lo.reshape(-1, 1), y)
    a = c.coef[0] / c.scale[0]
    return Platt(float(a), float(c.intercept - a * c.mean[0]))


def fit_layers(rows: list[dict], cfg: VerifyCalibConfig) -> tuple[dict, Platt]:
    lo = np.array([r["logodds"] for r in rows])
    y = np.array([r["answer"] for r in rows])
    pooled = platt_of(lo, y)
    per = {}
    for q in sorted({r["question"] for r in rows}):
        mask = np.array([r["question"] == q for r in rows])
        if mask.sum() >= cfg.min_per_question and len(set(y[mask].tolist())) == 2:
            per[q] = platt_of(lo[mask], y[mask])
    return per, pooled


def held_out(rows: list[dict], cfg: VerifyCalibConfig) -> np.ndarray:
    """``p_yes`` of each frame from layers fitted on the other sessions."""
    p = np.zeros(len(rows))
    for s in sorted({r["session"] for r in rows}):
        rest = [r for r in rows if r["session"] != s]
        if len({r["answer"] for r in rest}) < 2:
            continue
        per, pooled = fit_layers(rest, cfg)
        for i, r in enumerate(rows):
            if r["session"] == s:
                p[i] = per.get(r["question"], pooled)(r["logodds"])
    return p


def metrics(p: np.ndarray, y: np.ndarray, tau: float, cfg: VerifyCalibConfig) -> dict:
    if len(set(y.tolist())) < 2:
        return {"n": len(y)}
    curve = cal.reliability_curve(p, y.astype(np.float64), cfg.ece_bins)
    c = VerifierCalibration.fit(p, y, tau)
    return {
        "n": len(y),
        "positives": int(y.sum()),
        "auroc": auroc(p, y),
        "ece": float(curve.ece),
        "sensitivity": c.sensitivity,
        "specificity": c.specificity,
    }


def run(
    bundle: Path, sessions: list[Path], out: Path, models: Path, scorer, exp_id=None
):
    cfg, need_cfg = VerifyCalibConfig(), NeedConfig()
    scene = m.SceneGraph.model_validate_json((bundle / "scene_graph.json").read_text())
    places = {c.id: c for c in cards(scene)}
    rows = [r for s in sessions for r in labelled_frames(s, cfg)]
    rows = [r for r in rows if r["place"] in places]
    for r in rows:
        r["logodds"] = scorer.logodds(
            query_jpeg(r["image"], cfg), places[r["place"]], r["question"]
        )
    if len({r["answer"] for r in rows}) < 2:
        raise ValueError("the frames need both answers")
    y = np.array([r["answer"] for r in rows])
    p = held_out(rows, cfg)
    tau = need_cfg.verifier_accept
    doc = {
        "config": cfg.model_dump(),
        "frames": len(rows),
        "sessions": [str(s) for s in sessions],
        "held_out": {
            "all": metrics(p, y, tau, cfg),
            **{
                q: metrics(
                    p[[r["question"] == q for r in rows]],
                    y[[r["question"] == q for r in rows]],
                    tau,
                    cfg,
                )
                for q in sorted({r["question"] for r in rows})
            },
        },
    }
    per, pooled = fit_layers(rows, cfg)
    fit = VerifierFit(
        version=cfg.version,
        platt=per,
        pooled=pooled,
        calibration=VerifierCalibration.fit(p, y, tau),
        template_sha256=PromptTemplate.load(VERIFY_TEMPLATE).sha256,
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "frames.jsonl").write_text(
        "".join(
            json.dumps({**r, "p_held_out": float(q)}) + "\n"
            for r, q in zip(rows, p, strict=True)
        )
    )
    (out / "report.json").write_text(json.dumps(doc, indent=1) + "\n")
    models.mkdir(parents=True, exist_ok=True)
    (models / "current.json").write_text(json.dumps(fit.to_dict(), indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                exp_id,
                {"verify_calib": cfg, "need": need_cfg},
                extra={"bundle": str(bundle), "fit": fit.to_dict()},
            ),
            out,
        )
    return doc


def main(argv: list[str] | None = None) -> int:
    from beliefnav_need.vllm import VllmModel, VllmModelConfig

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    ap.add_argument("sessions", type=Path, nargs="+")
    a = ap.parse_args(argv)
    data = Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()
    scorer = VlmScorer(VllmModel(VllmModelConfig(timeout_s=180.0)))
    doc = run(a.bundle, a.sessions, a.out, data / "models/verifier", scorer, a.exp_id)
    print(json.dumps(doc["held_out"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
