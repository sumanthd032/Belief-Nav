"""Offline fitting on labelled needs: calibrator and classifier (training
split), conformal thresholds (calibration split)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from beliefnav_need.calibrate import ScoreCalibrator
from beliefnav_need.classify import NeedClassifier
from beliefnav_need.embed import Embedder
from beliefnav_need.pipeline import NeedPipeline, Raw


class LabelledNeed(Protocol):
    """What fitting needs from a labelled need (the simulator's ``Need``)."""

    text: str
    need_class: str
    relevant: list[str]
    satisfying: list[str]


def labels(pipe: NeedPipeline, raw: Raw, ids: Sequence[str]) -> NDArray[np.bool_]:
    wanted = set(ids)
    return np.array([pipe.cards[int(i)].id in wanted for i in raw.index])


def fit_calibrator(
    pipe: NeedPipeline, needs: Sequence[LabelledNeed]
) -> ScoreCalibrator:
    xs, ys, gs = [], [], []
    for k, n in enumerate(needs):
        raw = pipe.raw(n.text)
        xs.append(pipe.features(raw))
        ys.append(labels(pipe, raw, n.relevant))
        gs.append(np.full(len(raw.index), k))
    return ScoreCalibrator.fit(
        np.vstack(xs),
        np.concatenate(ys).astype(np.float64),
        groups=np.concatenate(gs),
        cfg=pipe.cfg,
    )


def fit_classifier(
    pipe: NeedPipeline, needs: Sequence[LabelledNeed], embedder: Embedder
) -> NeedClassifier:
    raws = [pipe.raw(n.text) for n in needs]
    return NeedClassifier(embedder).fit(
        [n.text for n in needs],
        [r.expansions for r in raws],
        [n.need_class for n in needs],
    )


def fit(
    pipe: NeedPipeline, train: Sequence[LabelledNeed], embedder: Embedder
) -> NeedPipeline:
    pipe.calibrator = fit_calibrator(pipe, train)
    pipe.classifier = fit_classifier(pipe, train, embedder)
    return pipe
