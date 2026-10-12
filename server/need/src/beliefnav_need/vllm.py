"""The server backend: a model served by vLLM's OpenAI-compatible API.

Implements the same ``NeedModel`` interface and prompt templates as the CPU
backend in ``hf.py``. Scoring asks for one token with the top log-probs and
reads P(Yes) from the Yes and No answers; vLLM applies the model's own chat
template. Requests use the standard library, so this module needs neither
torch nor an HTTP client package.
"""

from __future__ import annotations

import json
import math
import urllib.request
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.config.base import Config
from beliefnav_need.cards import PlaceCard
from beliefnav_need.hf import parse_list
from beliefnav_need.model import TEMPLATE_VERSION, PromptTemplate

Post = Callable[[str, dict], dict]


class VllmModelConfig(Config):
    base_url: str = "http://127.0.0.1:8001"
    # The name vLLM serves the model under (``--served-model-name``).
    model: str = "need-model"
    # Hugging Face id and revision of the served checkpoint, for the records.
    checkpoint: str = ""
    revision: str = ""
    # vLLM returns at most 20 top log-probs per position.
    top_logprobs: int = 20
    max_items: int = 8
    max_new_tokens: int = 96
    concurrency: int = 16
    timeout_s: float = 60.0
    # Qwen3 text models think before answering unless this is off; chat
    # templates without the switch ignore it.
    enable_thinking: bool = False


def http_post(timeout_s: float) -> Post:
    def post(url: str, body: dict) -> dict:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read())

    return post


def p_yes(top: Sequence[dict]) -> float:
    """P(Yes) renormalised over the answers Yes and No.

    ``top`` is the ``top_logprobs`` list of the first generated token. Token
    variants of one answer (with a leading space, other casing) are summed.
    An answer missing from the list gets the lowest listed log-prob, an upper
    bound on its true value.
    """
    mass = {"yes": 0.0, "no": 0.0}
    for t in top:
        word = t["token"].strip().lower()
        if word in mass:
            mass[word] += math.exp(t["logprob"])
    floor = math.exp(min(t["logprob"] for t in top)) if top else 0.0
    yes = mass["yes"] or floor
    no = mass["no"] or floor
    return yes / (yes + no) if yes + no > 0 else 0.5


class VllmModel:
    template_version = TEMPLATE_VERSION

    def __init__(self, cfg: VllmModelConfig | None = None, post: Post | None = None):
        self.cfg = cfg or VllmModelConfig()
        self.name = f"vllm:{self.cfg.checkpoint or self.cfg.model}@{self.cfg.revision}"
        self.post = post or http_post(self.cfg.timeout_s)
        self.score_template = PromptTemplate.load("score")
        self.expand_template = PromptTemplate.load("expand")

    def _chat(self, messages: list[dict], **extra: object) -> dict:
        body = {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": 0.0,
            "chat_template_kwargs": {"enable_thinking": self.cfg.enable_thinking},
            **extra,
        }
        return self.post(f"{self.cfg.base_url}/v1/chat/completions", body)

    def score_one(self, need: str, place: PlaceCard) -> float:
        out = self._chat(
            self.score_template.messages(need=need, place=place.describe()),
            max_tokens=1,
            logprobs=True,
            top_logprobs=self.cfg.top_logprobs,
        )
        return p_yes(out["choices"][0]["logprobs"]["content"][0]["top_logprobs"])

    def score(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        with ThreadPoolExecutor(self.cfg.concurrency) as pool:
            out = list(pool.map(lambda p: self.score_one(need, p), places))
        return np.asarray(out, dtype=np.float64)

    def expand(self, need: str) -> list[str]:
        out = self._chat(
            self.expand_template.messages(need=need, max_items=self.cfg.max_items),
            max_tokens=self.cfg.max_new_tokens,
        )
        return parse_list(out["choices"][0]["message"]["content"], self.cfg.max_items)
