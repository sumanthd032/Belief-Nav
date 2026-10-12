"""A small open model on the CPU through Hugging Face transformers.

For development on the laptop (Step 3); the server backend (vLLM, Step 5)
implements the same ``NeedModel`` interface with the same prompt templates.
torch and transformers are imported lazily and installed only with the
``llm`` dependency group.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.config.base import Config
from beliefnav_need.cards import PlaceCard
from beliefnav_need.model import TEMPLATE_VERSION, PromptTemplate, sigmoid


class HfModelConfig(Config):
    model_id: str = "Qwen/Qwen2.5-0.5B-Instruct"
    revision: str = "7ae557604adf67be50417f59c2c2f167def9a775"
    dtype: str = "float32"
    batch_size: int = 8
    max_items: int = 8
    max_new_tokens: int = 96
    threads: int = 4


def parse_list(text: str, max_items: int) -> list[str]:
    """The first JSON list of strings in ``text``; empty when there is none."""
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        items = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(items, list):
        return []
    out = [str(x).strip() for x in items if isinstance(x, str) and x.strip()]
    return out[:max_items]


class HfModel:
    template_version = TEMPLATE_VERSION

    def __init__(self, cfg: HfModelConfig | None = None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.cfg = cfg or HfModelConfig()
        self.name = f"hf:{self.cfg.model_id}@{self.cfg.revision}"
        torch.set_num_threads(self.cfg.threads)
        self._torch = torch
        self.tok = AutoTokenizer.from_pretrained(
            self.cfg.model_id, revision=self.cfg.revision
        )
        self.tok.padding_side = "left"
        self.model = AutoModelForCausalLM.from_pretrained(
            self.cfg.model_id,
            revision=self.cfg.revision,
            dtype=getattr(torch, self.cfg.dtype),
        )
        self.model.eval()
        self.score_template = PromptTemplate.load("score")
        self.expand_template = PromptTemplate.load("expand")
        self.yes_id = self._first_token("Yes")
        self.no_id = self._first_token("No")

    def _first_token(self, word: str) -> int:
        return self.tok.encode(word, add_special_tokens=False)[0]

    def _prompt(self, messages: list[dict[str, str]]) -> str:
        return self.tok.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )

    def score(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        return sigmoid(self.logodds(need, places))

    def logodds(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        torch = self._torch
        prompts = [
            self._prompt(self.score_template.messages(need=need, place=p.describe()))
            for p in places
        ]
        out: list[float] = []
        bs = self.cfg.batch_size
        with torch.inference_mode():
            for i in range(0, len(prompts), bs):
                enc = self.tok(prompts[i : i + bs], return_tensors="pt", padding=True)
                logits = self.model(**enc).logits[:, -1, :]
                # Over the two answers, log P(Yes) - log P(No) is the logit gap.
                two = logits[:, [self.yes_id, self.no_id]].double()
                out.extend((two[:, 0] - two[:, 1]).tolist())
        return np.asarray(out, dtype=np.float64)

    def expand(self, need: str) -> list[str]:
        torch = self._torch
        prompt = self._prompt(
            self.expand_template.messages(need=need, max_items=self.cfg.max_items)
        )
        enc = self.tok(prompt, return_tensors="pt")
        with torch.inference_mode():
            gen = self.model.generate(
                **enc, max_new_tokens=self.cfg.max_new_tokens, do_sample=False
            )
        text = self.tok.decode(
            gen[0, enc.input_ids.shape[1] :], skip_special_tokens=True
        )
        return parse_list(text, self.cfg.max_items)
