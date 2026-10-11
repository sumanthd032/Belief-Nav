"""Text embedders for retrieval (docs/07 §5.2 step 2).

``HashingEmbedder`` is a deterministic, dependency-free embedder for tests
and simulation: signed feature hashing of stemmed words and character
n-grams. ``HfEmbedder`` runs a small embedding model on the CPU (E5 style,
with "query: " and "passage: " prefixes and mean pooling).
"""

from __future__ import annotations

import zlib
from collections.abc import Sequence
from typing import Literal, Protocol

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.config.base import Config
from beliefnav_need.text import STOPWORDS, stem, words

Kind = Literal["query", "passage"]


class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str], kind: Kind) -> NDArray[np.float64]:
        """L2-normalised rows, one per text."""
        ...


class HashingEmbedderConfig(Config):
    dim: int = 1024
    ngram: int = 4
    word_weight: float = 2.0


def _normalise(x: NDArray[np.float64]) -> NDArray[np.float64]:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    n[n == 0.0] = 1.0
    return x / n


class HashingEmbedder:
    name = "hashing"

    def __init__(self, cfg: HashingEmbedderConfig | None = None):
        self.cfg = cfg or HashingEmbedderConfig()

    def _features(self, text: str) -> list[tuple[str, float]]:
        out = []
        for w in words(text):
            if w in STOPWORDS:
                continue
            s = stem(w)
            out.append(("w:" + s, self.cfg.word_weight))
            padded = f"<{s}>"
            n = self.cfg.ngram
            out += [("c:" + padded[i : i + n], 1.0) for i in range(len(padded) - n + 1)]
        return out

    def embed(self, texts: Sequence[str], kind: Kind) -> NDArray[np.float64]:
        x = np.zeros((len(texts), self.cfg.dim))
        for i, t in enumerate(texts):
            for f, w in self._features(t):
                h = zlib.crc32(f.encode())
                sign = 1.0 if (h >> 31) & 1 else -1.0
                x[i, h % self.cfg.dim] += sign * w
        return _normalise(x)


class HfEmbedderConfig(Config):
    model_id: str = "intfloat/multilingual-e5-small"
    revision: str = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
    batch_size: int = 32
    threads: int = 4


class HfEmbedder:
    def __init__(self, cfg: HfEmbedderConfig | None = None):
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.cfg = cfg or HfEmbedderConfig()
        self.name = f"hf:{self.cfg.model_id}@{self.cfg.revision}"
        torch.set_num_threads(self.cfg.threads)
        self._torch = torch
        self.tok = AutoTokenizer.from_pretrained(
            self.cfg.model_id, revision=self.cfg.revision
        )
        self.model = AutoModel.from_pretrained(
            self.cfg.model_id, revision=self.cfg.revision
        )
        self.model.eval()

    def embed(self, texts: Sequence[str], kind: Kind) -> NDArray[np.float64]:
        torch = self._torch
        rows = []
        bs = self.cfg.batch_size
        with torch.inference_mode():
            for i in range(0, len(texts), bs):
                batch = [f"{kind}: {t}" for t in texts[i : i + bs]]
                enc = self.tok(
                    batch, return_tensors="pt", padding=True, truncation=True
                )
                hidden = self.model(**enc).last_hidden_state
                mask = enc.attention_mask.unsqueeze(-1).to(hidden.dtype)
                mean = (hidden * mask).sum(1) / mask.sum(1)
                rows.append(mean.float().numpy())
        return _normalise(np.concatenate(rows).astype(np.float64))
