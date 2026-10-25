"""Place proposals with text (S12.1, D-0201): the POI detector of the mapping
run with the kinds of place the need service asks for, then a caption and
suggested affordances for each proposal from the resident vision-language
model, for the Map Studio review (S12.2).

The detection is ``stages.run_pois`` on a finished run's stage outputs,
written to its own folder, so the run that published maps stay as they are.
Each proposal's best view is cropped (with a margin), turned upright and
shown to the model with the detector's label (prompt ``propose-v1``); the
model says whether the crop really shows that kind of object, writes a
caption, and picks affordances from the need service's vocabulary. Nothing
here enters a map until a person accepts it.

Run from ``server/`` (vLLM service running; the detector shares the GPU):
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.proposals RUN_DIR --out DIR
"""

from __future__ import annotations

import argparse
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from beliefnav_core.config import Config, PoiProposalConfig

# Kinds of place needs ask for that the Step 7 vocabulary lacks (D-0201).
NEED_CLASSES = (
    "printer",
    "photocopier",
    "power socket",
    "sofa",
    "vending machine",
    "water dispenser",
    "shoe rack",
)
# The affordance words of the need service (D-0207), for the suggestions.
AFFORDANCES = (
    "drinking water",
    "washroom",
    "seating",
    "print",
    "photocopy",
    "charging",
    "notices",
    "first aid",
    "fire extinguisher",
    "snacks",
    "shoe rack",
    "waste bin",
)


class ProposalTextConfig(Config):
    crop_margin: float = 0.25
    crop_min_px: int = 96
    jpeg_quality: int = 90
    max_tokens: int = 200
    concurrency: int = 8


def detector_config() -> PoiProposalConfig:
    base = PoiProposalConfig()
    taps = {**base.tap_classes, "shoe rack": ("shoe rack",)}
    return base.model_copy(
        update={"vocabulary": base.vocabulary + NEED_CLASSES, "tap_classes": taps}
    )


def crop(image: str, box: list[float], turns: int, cfg: ProposalTextConfig) -> bytes:
    from PIL import Image

    with Image.open(image) as im:
        x0, y0, x1, y1 = box
        mw = max((x1 - x0) * cfg.crop_margin, (cfg.crop_min_px - (x1 - x0)) / 2, 0)
        mh = max((y1 - y0) * cfg.crop_margin, (cfg.crop_min_px - (y1 - y0)) / 2, 0)
        c = im.convert("RGB").crop(
            (
                max(0, int(x0 - mw)),
                max(0, int(y0 - mh)),
                min(im.width, int(x1 + mw)),
                min(im.height, int(y1 + mh)),
            )
        )
        c = c.rotate(90 * turns, expand=True)
        buf = io.BytesIO()
        c.save(buf, "JPEG", quality=cfg.jpeg_quality)
        return buf.getvalue()


def parse(text: str) -> dict:
    """The first JSON object in the reply, with affordances kept to the list."""
    start, end = text.find("{"), text.rfind("}")
    try:
        d = json.loads(text[start : end + 1]) if start >= 0 < end else {}
    except json.JSONDecodeError:
        d = {}
    aff = [a for a in d.get("affordances", []) if a in AFFORDANCES]
    return {
        "shows": bool(d.get("shows", False)),
        "caption": str(d.get("caption", "")).strip(),
        "affordances": aff,
    }


def describe(model, jpeg: bytes, label: str, cfg: ProposalTextConfig) -> dict:
    from beliefnav_need.model import PromptTemplate
    from beliefnav_need.vlm_verify import image_url

    [system, user] = PromptTemplate.load("propose").messages(
        label=label, affordances=", ".join(AFFORDANCES)
    )
    out = model._chat(
        [
            system,
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": image_url(jpeg)}},
                    {"type": "text", "text": user["content"]},
                ],
            },
        ],
        max_tokens=cfg.max_tokens,
    )
    return parse(out["choices"][0]["message"]["content"])


def run(run_dir: Path, out: Path, model, cfg: ProposalTextConfig) -> dict:
    from beliefnav_map import features, keyframes
    from beliefnav_map.pipeline import Context
    from beliefnav_map.stages import run_pois

    sessions = [
        Path(s["path"])
        for s in json.loads((run_dir / "run.json").read_text())["sessions"]
    ]
    out.mkdir(parents=True, exist_ok=True)
    det_cfg = detector_config()
    result = run_pois(Context(run_dir, sessions), det_cfg, out)
    doc = json.loads((out / "pois.json").read_text())
    kfs = {
        f"{k.session}/{k.t_ns}": k
        for k in keyframes.read(run_dir / "stages/keyframes/keyframes.jsonl")
    }

    def text_of(p: dict) -> dict:
        bv = p["best_view"]
        k = kfs.get(bv["keyframe"])
        turns = features.upright_turns(np.asarray(k.T_A_Cgl)) if k else 0
        return describe(
            model, crop(bv["image"], bv["box"], turns, cfg), p["label"], cfg
        )

    with ThreadPoolExecutor(cfg.concurrency) as pool:
        texts = list(pool.map(text_of, doc["proposals"]))
    for p, t in zip(doc["proposals"], texts, strict=True):
        p.update(t)
    (out / "pois.json").write_text(json.dumps(doc, indent=1) + "\n")
    by: dict[str, list[bool]] = {}
    for p in doc["proposals"]:
        by.setdefault(p["label"], []).append(p["shows"])
    summary = {
        "proposals": len(doc["proposals"]),
        "recall": result["recall"],
        "by_label": {
            k: {"n": len(v), "model_agrees": sum(v)} for k, v in sorted(by.items())
        },
        "with_affordances": sum(bool(p["affordances"]) for p in doc["proposals"]),
        "detector": det_cfg.model_dump(mode="json"),
        "config": cfg.model_dump(),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def main(argv: list[str] | None = None) -> int:
    from beliefnav_need.vllm import VllmModel, VllmModelConfig

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    model = VllmModel(VllmModelConfig(timeout_s=180.0))
    s = run(a.run_dir, a.out, model, ProposalTextConfig())
    print(
        json.dumps(
            {k: v for k, v in s.items() if k not in ("detector", "config")}, indent=1
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
