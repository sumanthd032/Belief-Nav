"""Localization calibrators (S9.5, docs/10 P3.5, docs/07 §2.2 and §3.2).

From the candidates of a harness run (``localize_eval``, one variant):

- ``p_correct``: a logistic calibrator on the fix features ``phi``, fitted on
  candidates that pass the gravity gate, labelled correct at the loosest
  threshold on the right floor. Its error is reported on held-out sessions
  (fit on one held-out walk, test on the other, and the other way round)
  and against the inlier prior it replaces.
- Covariance inflation: the factor ``k`` such that the mean 4-DoF NEES of
  correct candidates, with the truth's own uncertainty added, is 4:
  ``mean e^T (k P + G)^-1 e = 4``.

Both are written to ``$BELIEFNAV_DATA/localization/<map_version>/calibrators``
where the server reads them.

Run from ``server/``:
    uv run --group gpu python -m beliefnav_eval.localize_calib \\
        --candidates RUN/candidates.jsonl --variant default --map-version V
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import optimize

from beliefnav_api.localize.pipeline import FEATURES, PCorrect, phi
from beliefnav_core.calibration.calibrators import LogisticCalibrator
from beliefnav_core.calibration.metrics import brier, ece, nees_consistency
from beliefnav_core.config import LocalizationConfig
from beliefnav_core.paths import data_root

DOF = 4


def load(path: Path, variant: str) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return [r for r in rows if r["variant"] == variant and r.get("gravity_ok")]


def coarse(rows: list[dict], skip: set[str], ok_m: float, bad_m: float) -> list[dict]:
    """Candidates of frames without a reference truth, labelled against the
    joint-model truth (about 1 m off the map, E-09-01): correct within
    ``ok_m`` and 10 deg on the right floor, wrong beyond ``bad_m`` or on the
    wrong floor, left out in between. Without them the calibrator sees only
    frames that registered well and is overconfident on hard ones."""
    out = []
    for r in rows:
        if r["query"] in skip:
            continue
        good = r["right_floor"] and r["err_m"] <= ok_m and r["err_deg"] <= 10.0
        bad = (not r["right_floor"]) or r["err_m"] > bad_m
        if good or bad:
            out.append({**r, "correct": bool(good), "coarse": True})
    return out


def session_of(row: dict) -> str:
    return row["query"].split("/")[0]


def inflation(rows: list[dict]) -> float:
    """``k`` with mean 4-DoF NEES of ``k P + G`` equal to DOF."""
    e = [np.asarray(r["e4"]) for r in rows]
    p = [np.asarray(r["cov4"]) for r in rows]
    g = [np.diag(r["gt4"]) for r in rows]

    def gap(logk: float) -> float:
        k = float(np.exp(logk))
        return (
            float(
                np.mean(
                    [
                        ei @ np.linalg.solve(k * pi + gi, ei)
                        for ei, pi, gi in zip(e, p, g, strict=True)
                    ]
                )
            )
            - DOF
        )

    lo, hi = -10.0, 12.0
    if gap(lo) < 0:  # the truth alone already explains the errors
        return float(np.exp(lo))
    return float(np.exp(optimize.brentq(gap, lo, hi)))


def nees_with(rows: list[dict], k: float) -> np.ndarray:
    return np.array(
        [
            np.asarray(r["e4"])
            @ np.linalg.solve(
                k * np.asarray(r["cov4"]) + np.diag(r["gt4"]), np.asarray(r["e4"])
            )
            for r in rows
        ]
    )


def fit(rows: list[dict], l2: float | None = None) -> dict:
    x = np.array([phi(r) for r in rows])
    y = np.array([r["correct"] for r in rows], dtype=float)
    sessions = sorted({session_of(r) for r in rows})
    cfg = LocalizationConfig()
    l2 = cfg.p_correct_l2 if l2 is None else l2
    prior = PCorrect(cfg)
    p_prior = np.array([prior(r) for r in rows])
    held = {
        "prior_ece": float(ece(p_prior, y)),
        "prior_brier": float(brier(p_prior, y)),
    }
    if len(sessions) >= 2:
        p_cv = np.zeros(len(rows))
        for s in sessions:
            test = np.array([session_of(r) == s for r in rows])
            m = LogisticCalibrator.fit(x[~test], y[~test], l2=l2)
            p_cv[test] = m.predict(x[test])
        held.update(
            {
                "cv_ece": float(ece(p_cv, y)),
                "cv_brier": float(brier(p_cv, y)),
                "folds": sessions,
            }
        )
    model = LogisticCalibrator.fit(x, y, l2=l2)
    correct = [r for r in rows if r["correct"] and "e4" in r and not r.get("coarse")]
    k_all = inflation(correct) if correct else 1.0
    nees_cv = []
    for s in sessions:
        train = [r for r in correct if session_of(r) != s]
        test = [r for r in correct if session_of(r) == s]
        if train and test:
            nees_cv.extend(nees_with(test, inflation(train)).tolist())
    check = nees_consistency(nees_cv, DOF) if nees_cv else None
    return {
        "n": len(rows),
        "positives": int(y.sum()),
        "l2": l2,
        "features": list(FEATURES),
        # The phone's MixtureConfig.fix_prior_correct must equal this base
        # rate of the fit it calibrates against (docs/07 §3.3).
        "p_correct": {
            **model.to_dict(),
            "version": "logistic-v1",
            "prior_correct": float(y.mean()),
        },
        "held_out": held,
        "cov_inflation": {
            "factor": k_all,
            "dof": DOF,
            "nees_raw_median": float(np.median(nees_with(correct, 1.0)))
            if correct
            else None,
            "nees_cv_mean": float(np.mean(nees_cv)) if nees_cv else None,
            "nees_cv_median": float(np.median(nees_cv)) if nees_cv else None,
            "nees_cv_interval": [check.lower, check.upper] if check else None,
            "n": len(correct),
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--candidates", type=Path, required=True)
    ap.add_argument("--variant", default="default")
    ap.add_argument("--map-version", required=True)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--coarse-candidates", type=Path, default=None)
    ap.add_argument("--coarse-variant", default="default")
    ap.add_argument("--ok-m", type=float, default=3.0)
    ap.add_argument("--bad-m", type=float, default=5.0)
    a = ap.parse_args(argv)
    rows = load(a.candidates, a.variant)
    if a.coarse_candidates is not None:
        skip = {r["query"] for r in rows}
        extra = coarse(
            load(a.coarse_candidates, a.coarse_variant), skip, a.ok_m, a.bad_m
        )
        rows = rows + extra
        print(
            f"{len(extra)} coarse-labelled candidates from frames"
            " without a reference truth"
        )
    res = fit(rows)
    out = a.out or data_root() / "localization" / a.map_version / "calibrators"
    out.mkdir(parents=True, exist_ok=True)
    (out / "p_correct.json").write_text(json.dumps(res["p_correct"], indent=1) + "\n")
    (out / "cov_inflation.json").write_text(
        json.dumps(res["cov_inflation"], indent=1) + "\n"
    )
    (out / "fit_report.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "p_correct"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
