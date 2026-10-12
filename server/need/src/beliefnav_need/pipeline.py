"""Scoring a need against the building (docs/06 §4 steps 2 to 7).

``raw`` runs the model-dependent part (expand, retrieve, score) and is cached
by text, since it does not depend on time. ``score`` adds the calibrated
score, the availability at the context time, the satisfaction probability
``p_c = s̃_c a_c`` and the predicted need class.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np
from numpy.typing import NDArray

from beliefnav_core.config import NeedConfig, ScoreFeature
from beliefnav_core.schemas import maps as m
from beliefnav_need.availability import Timetable, VerificationCache, availability
from beliefnav_need.calibrate import ScoreCalibrator, features, overlap
from beliefnav_need.cards import PlaceCard
from beliefnav_need.classify import NAMED_PLACE, NeedClassifier
from beliefnav_need.model import NeedModel, sigmoid
from beliefnav_need.retrieval import Retriever


@dataclass(frozen=True)
class Raw:
    text: str
    expansions: tuple[str, ...]
    index: NDArray[np.int64]
    similarity: NDArray[np.float64]
    named: frozenset[int]
    s: NDArray[np.float64]
    overlap: NDArray[np.float64]
    # log P(Yes) - log P(No) from the backend, unclipped (D-0092).
    logodds: NDArray[np.float64]


@dataclass(frozen=True)
class Scored:
    raw: Raw
    s_cal: NDArray[np.float64]
    avail: NDArray[np.float64]
    p: NDArray[np.float64]
    need_class: str

    @property
    def index(self) -> NDArray[np.int64]:
        return self.raw.index


class NeedPipeline:
    def __init__(
        self,
        scene: m.SceneGraph,
        timetables: dict[str, Timetable],
        model: NeedModel,
        retriever: Retriever,
        cfg: NeedConfig | None = None,
        calibrator: ScoreCalibrator | None = None,
        classifier: NeedClassifier | None = None,
    ):
        self.cfg = cfg or NeedConfig()
        self.nodes = {n.id: n for n in scene.nodes}
        self.timetables = timetables
        self.model = model
        self.retriever = retriever
        self.cards: list[PlaceCard] = retriever.places
        self.calibrator = calibrator
        self.classifier = classifier
        self.cache = VerificationCache(self.cfg.verification_half_life_h)
        self._raw: dict[str, Raw] = {}

    def raw(self, text: str) -> Raw:
        hit = self._raw.get(text)
        if hit is not None:
            return hit
        expansions = tuple(self.model.expand(text)[: self.cfg.max_expansions])
        r = self.retriever.retrieve(text, expansions)
        places = [self.cards[int(i)] for i in r.index]
        lo = self.model.logodds(text, places)
        out = Raw(
            text=text,
            expansions=expansions,
            index=r.index,
            similarity=r.similarity,
            named=r.named,
            s=sigmoid(lo),
            overlap=np.array([overlap(expansions, p) for p in places]),
            logodds=lo,
        )
        self._raw[text] = out
        return out

    def features(self, raw: Raw) -> NDArray[np.float64]:
        share = 1.0 / len(raw.named) if raw.named else 0.0
        named = [share if int(i) in raw.named else 0.0 for i in raw.index]
        lo = raw.logodds if self.cfg.score_feature == ScoreFeature.LOGODDS else None
        return features(raw.s, raw.similarity, raw.overlap, named, lo)

    def names_a_room(self, raw: Raw) -> bool:
        return any(self.cards[i].kind == m.SceneKind.ROOM.value for i in raw.named)

    def availability(self, index: Sequence[int], t: datetime) -> NDArray[np.float64]:
        prior = self.cfg.default_availability_prior
        return np.array(
            [
                availability(
                    self.nodes[self.cards[int(i)].id],
                    self.timetables,
                    t,
                    prior,
                    self.cache,
                )
                for i in index
            ]
        )

    def score(self, text: str, t: datetime) -> Scored:
        if self.calibrator is None or self.classifier is None:
            raise RuntimeError("fit the calibrator and the classifier first")
        raw = self.raw(text)
        s_cal = self.calibrator.predict(self.features(raw))
        need_class = self.classifier.predict(
            text, raw.expansions, self.names_a_room(raw)
        )
        # A named destination is wanted as such: a lecture in CR 504 does not
        # stop anyone walking there.
        if need_class == NAMED_PLACE:
            avail = np.ones(len(raw.index))
        else:
            avail = self.availability(raw.index, t)
        return Scored(raw, s_cal, avail, s_cal * avail, need_class)
