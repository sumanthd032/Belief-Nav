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
from beliefnav_need.model import TEMPLATE_VERSION, PromptTemplate, sigmoid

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


def logodds(top: Sequence[dict]) -> float:
    """log P(Yes) - log P(No) from the ``top_logprobs`` of the first token.

    Token variants of one answer (a leading space, other casing) are summed in
    log space, so no probability near 1 is formed (D-0092). An answer missing
    from the list gets the lowest listed log-prob, an upper bound on its true
    value, so the log-odds are then a bound in the right direction.
    """
    groups: dict[str, list[float]] = {"yes": [], "no": []}
    for t in top:
        word = t["token"].strip().lower()
        if word in groups:
            groups[word].append(float(t["logprob"]))
    if not top:
        return 0.0
    floor = min(float(t["logprob"]) for t in top)

    def lse(xs: list[float]) -> float:
        if not xs:
            return floor
        m = max(xs)
        return m + math.log(sum(math.exp(x - m) for x in xs))

    return lse(groups["yes"]) - lse(groups["no"])


def p_yes(top: Sequence[dict]) -> float:
    """P(Yes) renormalised over the answers Yes and No."""
    return float(sigmoid(np.array([logodds(top)]))[0])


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

    def logodds_one(self, need: str, place: PlaceCard) -> float:
        out = self._chat(
            self.score_template.messages(need=need, place=place.describe()),
            max_tokens=1,
            logprobs=True,
            top_logprobs=self.cfg.top_logprobs,
        )
        return logodds(out["choices"][0]["logprobs"]["content"][0]["top_logprobs"])

    def logodds(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        with ThreadPoolExecutor(self.cfg.concurrency) as pool:
            out = list(pool.map(lambda p: self.logodds_one(need, p), places))
        return np.asarray(out, dtype=np.float64)

    def score(self, need: str, places: Sequence[PlaceCard]) -> NDArray[np.float64]:
        return sigmoid(self.logodds(need, places))

    def expand(self, need: str) -> list[str]:
        out = self._chat(
            self.expand_template.messages(need=need, max_items=self.cfg.max_items),
            max_tokens=self.cfg.max_new_tokens,
        )
        return parse_list(out["choices"][0]["message"]["content"], self.cfg.max_items)
