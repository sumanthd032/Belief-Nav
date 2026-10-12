"""Score fusion and calibration (docs/07 §5.2 step 4 and §9).

``s̃ = sigmoid(w . z + b)`` over features of a (need, place) pair: the model's
log-odds, the retrieval similarity, the affordance overlap between the
expansions and the place, and the name share (``1/k`` when the need names
this place and ``k - 1`` others with the same name, else 0). Pairs found by
name and pairs found by meaning are different processes, so each gets its
own logistic model. The label is "the place is of a kind that satisfies the
need"; time enters through ``a_c`` (D-0053). Fitted on the training split only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from beliefnav_core.calibration import LogisticCalibrator, log_loss
from beliefnav_core.config import NeedConfig
from beliefnav_need.cards import PlaceCard
from beliefnav_need.text import terms

# Model probabilities are clipped to [EPS, 1 - EPS] before taking log-odds.
EPS = 1e-6
FEATURES = ("model_logit", "similarity", "overlap", "name_share")
# Columns used by the model for pairs found by name and for the others.
NAMED_COLUMNS = (0, 1, 3)
OTHER_COLUMNS = (0, 1, 2)


def overlap(expansions: Sequence[str], place: PlaceCard) -> float:
    """Share of the expansion terms that the place's affordances mention."""
    need_terms = {t for e in expansions for t in terms(e)}
    if not need_terms:
        return 0.0
    place_terms = {t for a in (*place.affordances, *place.services) for t in terms(a)}
    return len(need_terms & place_terms) / len(need_terms)


def features(
    s: ArrayLike,
    sim: ArrayLike,
    ov: ArrayLike,
    name_share: ArrayLike,
    logodds: ArrayLike | None = None,
) -> NDArray[np.float64]:
    """Feature rows of the pairs. The model column is the backend's log-odds
    when given (D-0092); otherwise the log-odds of P(Yes) clipped to
    [EPS, 1 - EPS], the Step 3 feature, which ties every pair a confident
    model scores beyond the clip."""
    if logodds is None:
        p = np.clip(np.asarray(s, dtype=np.float64), EPS, 1.0 - EPS)
        model = np.log(p / (1.0 - p))
    else:
        model = np.asarray(logodds, dtype=np.float64)
    return np.column_stack([model, sim, ov, np.asarray(name_share, dtype=np.float64)])


# Candidate models per group of pairs (D-0092): columns of the feature rows,
# and whether the model is fitted on every pair ("pooled") or the group only.
OTHER_CANDIDATES = {"fused": OTHER_COLUMNS, "logodds": (0,)}
NAMED_CANDIDATES = {"fused": NAMED_COLUMNS, "logodds": (0,), "pooled": (0,)}


def _holdout_mask(
    groups: NDArray[np.int64], share: float, seed: int
) -> NDArray[np.bool_]:
    """Pairs of a random share of the needs, so no need is on both sides."""
    ids = np.unique(groups)
    rng = np.random.default_rng(seed)
    held = rng.choice(ids, size=max(1, round(share * len(ids))), replace=False)
    return np.isin(groups, held)


@dataclass(frozen=True)
class ScoreCalibrator:
    other: LogisticCalibrator
    named: LogisticCalibrator | None
    other_columns: tuple[int, ...] = OTHER_COLUMNS
    named_columns: tuple[int, ...] = NAMED_COLUMNS
    # Which candidate each group uses: "fused", "logodds" or "pooled"
    # (D-0092); "fused" everywhere is the Step 3 calibrator.
    other_choice: str = "fused"
    named_choice: str = "fused"
    selection: dict[str, Any] | None = None

    @classmethod
    def fit(
        cls,
        x: ArrayLike,
        y: ArrayLike,
        groups: ArrayLike | None = None,
        cfg: NeedConfig | None = None,
    ) -> ScoreCalibrator:
        """Without ``groups`` and a config that asks for selection, the Step 3
        fit: one fused model for pairs found by name, one for the others."""
        xs = np.asarray(x, dtype=np.float64)
        ys = np.asarray(y, dtype=np.float64)
        if groups is None or cfg is None or not cfg.calibrator_selection:
            return cls._fit_fused(xs, ys)
        return cls._fit_selected(xs, ys, np.asarray(groups), cfg)

    @classmethod
    def _fit_fused(cls, xs: NDArray[np.float64], ys: NDArray[np.float64]):
        by_name = xs[:, 3] > 0.0
        named = None
        if by_name.any() and 0.0 < ys[by_name].mean() < 1.0:
            named = LogisticCalibrator.fit(xs[by_name][:, NAMED_COLUMNS], ys[by_name])
        other = LogisticCalibrator.fit(xs[~by_name][:, OTHER_COLUMNS], ys[~by_name])
        return cls(other, named)

    @classmethod
    def _fit_selected(
        cls,
        xs: NDArray[np.float64],
        ys: NDArray[np.float64],
        groups: NDArray[np.int64],
        cfg: NeedConfig,
    ) -> ScoreCalibrator:
        """Each group keeps the candidate with the lowest held-out log-loss on
        a share of the training needs, then refits it on all of them."""
        held = _holdout_mask(
            groups, cfg.calibrator_holdout_share, cfg.calibrator_selection_seed
        )
        by_name = xs[:, 3] > 0.0
        report: dict[str, Any] = {}

        def score(cols, fit_rows, test_rows) -> float:
            if not fit_rows.any() or not test_rows.any():
                return float("inf")
            if not 0.0 < ys[fit_rows].mean() < 1.0:
                return float("inf")
            model = LogisticCalibrator.fit(xs[fit_rows][:, cols], ys[fit_rows])
            return log_loss(model.predict(xs[test_rows][:, cols]), ys[test_rows])

        other_loss = {
            k: score(c, ~by_name & ~held, ~by_name & held)
            for k, c in OTHER_CANDIDATES.items()
        }
        # Ties go to the simpler model.
        other_choice = min(("logodds", "fused"), key=lambda k: other_loss[k])
        other_cols = OTHER_CANDIDATES[other_choice]
        other = LogisticCalibrator.fit(xs[~by_name][:, other_cols], ys[~by_name])
        report["other"] = {"heldout_log_loss": other_loss, "choice": other_choice}

        n_named = int(by_name.sum())
        named_loss = {}
        if n_named >= cfg.min_named_pairs and 0.0 < ys[by_name].mean() < 1.0:
            for k, c in NAMED_CANDIDATES.items():
                fit_rows = ~held if k == "pooled" else by_name & ~held
                named_loss[k] = score(c, fit_rows, by_name & held)
            named_choice = min(
                ("pooled", "logodds", "fused"), key=lambda k: named_loss[k]
            )
        else:
            named_choice = "pooled"
        named_cols = NAMED_CANDIDATES[named_choice]
        rows = np.ones_like(by_name) if named_choice == "pooled" else by_name
        named = LogisticCalibrator.fit(xs[rows][:, named_cols], ys[rows])
        report["named"] = {
            "pairs": n_named,
            "heldout_log_loss": named_loss,
            "choice": named_choice,
        }
        return cls(
            other, named, other_cols, named_cols, other_choice, named_choice, report
        )

    def predict(self, x: ArrayLike) -> NDArray[np.float64]:
        xs = np.asarray(x, dtype=np.float64)
        out = self.other.predict(xs[:, self.other_columns])
        by_name = xs[:, 3] > 0.0
        if self.named is not None and by_name.any():
            out[by_name] = self.named.predict(xs[by_name][:, self.named_columns])
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "features": list(FEATURES),
            "other": {
                "choice": self.other_choice,
                "columns": list(self.other_columns),
                "model": self.other.to_dict(),
            },
            "named": None
            if self.named is None
            else {
                "choice": self.named_choice,
                "columns": list(self.named_columns),
                "model": self.named.to_dict(),
            },
            "selection": self.selection,
        }
