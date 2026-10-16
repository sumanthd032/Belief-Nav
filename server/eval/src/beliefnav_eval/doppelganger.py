"""S6.4 doppelganger variant: does a learned look-alike check catch the wrong
fixes of E-06-04 that the inlier count lets through?

Each fix of E-06-04 is checked with the Doppelgangers classifier (Cai et al.,
ICCV 2023): the query image against the top ``pairs_per_fix`` map images
MegaLoc retrieved from that fix's floor, LoFTR matches filtered by a
fundamental matrix as in the authors' pipeline, and the classifier's
probability that the pair shows the same place. A fix keeps the highest
probability of its pairs; the gated localizer drops fixes below a threshold
(the authors' default 0.8) and takes the one with most inliers among the rest.

Fix labels come from the belief replay's truth (ARCore carried into the floor
5 map by the right-place fixes nearby, ``belief_replay.truth_alignments``), so
the gated and plain localizers are judged against one reference.

LoFTR is kornia's port with the original outdoor weights (the ones the
Doppelgangers authors use); the classifier and its input builder are the
authors' code, imported from ``$BELIEFNAV_DATA/third_party/doppelgangers``.

Run from ``server/``:
    uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.doppelganger --out ~/bn-data/experiments/E-06-07
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

from beliefnav_core.config import AliasingConfig, Config, LocalizationConfig
from beliefnav_core.paths import data_root
from beliefnav_eval.belief_replay import fix_rows, truth_alignments
from beliefnav_map.aliasing import place_labels, ratio_ci, read_results


class DoppelgangerConfig(Config):
    """Every number of the doppelganger variant."""

    code_dir: str = "third_party/doppelgangers"  # under $BELIEFNAV_DATA
    classifier: str = "weights/doppelgangers_classifier_loftr.pt"
    loftr: str = "weights/outdoor_ds.ckpt"
    # The authors' test settings (configs/test_configs, script_sfm_disambiguation).
    image_size: int = 1024
    divisible_by: int = 8
    match_min_conf: float = 0.8
    f_ransac_px: float = 3.0
    f_confidence: float = 0.99
    classifier_input_dim: int = 10
    threshold: float = 0.8
    thresholds: tuple[float, ...] = (0.5, 0.8, 0.9, 0.95)
    pairs_per_fix: int = 3


# Classifier


class Checker:
    """LoFTR plus the Doppelgangers classifier on one GPU."""

    def __init__(self, cfg: DoppelgangerConfig) -> None:
        import kornia.feature as kf
        import torch

        root = data_root() / cfg.code_dir
        sys.path.insert(0, str(root))
        from doppelgangers.models.cnn_classifier import decoder
        from doppelgangers.utils.dataset import read_loftr_matches

        self.cfg, self.torch, self.read = cfg, torch, read_loftr_matches
        self.loftr = kf.LoFTR(pretrained=None)
        sd = torch.load(root / cfg.loftr, map_location="cpu", weights_only=True)
        self.loftr.load_state_dict(sd["state_dict"])
        self.loftr = self.loftr.eval().cuda()

        class _Cfg:
            input_dim = cfg.classifier_input_dim

        self.net = decoder(_Cfg())
        ck = torch.load(root / cfg.classifier, map_location="cpu", weights_only=True)
        self.net.load_state_dict(
            {k.removeprefix("module."): v for k, v in ck["dec"].items()}
        )
        self.net = self.net.eval().cuda()

    def _gray(self, path: Path):
        """The authors' ``read_image``: grey, longer edge resized, padded square."""
        import cv2

        c = self.cfg
        img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        h, w = img.shape
        s = c.image_size / max(h, w)
        w2 = max(c.divisible_by, round(w * s) // c.divisible_by * c.divisible_by)
        h2 = max(c.divisible_by, round(h * s) // c.divisible_by * c.divisible_by)
        side = max(h2, w2)
        pad = np.zeros((1, 1, side, side), np.float32)
        pad[0, 0, :h2, :w2] = cv2.resize(img, (w2, h2)) / 255.0
        mask = np.zeros((1, side, side), bool)
        mask[0, :h2, :w2] = True
        return pad, mask

    def same_place(self, q: Path, db: Path) -> float:
        import cv2

        c, torch = self.cfg, self.torch
        i0, m0 = self._gray(q)
        i1, m1 = self._gray(db)
        with torch.no_grad():
            out = self.loftr(
                {
                    "image0": torch.from_numpy(i0).cuda(),
                    "image1": torch.from_numpy(i1).cuda(),
                    "mask0": torch.from_numpy(m0).float().cuda(),
                    "mask1": torch.from_numpy(m1).float().cuda(),
                }
            )
        k0 = out["keypoints0"].cpu().numpy()
        k1 = out["keypoints1"].cpu().numpy()
        conf = out["confidence"].cpu().numpy()
        matches = None
        good = conf > c.match_min_conf
        if good.sum() >= 8:
            f, mask = cv2.findFundamentalMat(
                k0[good], k1[good], cv2.FM_RANSAC, c.f_ransac_px, c.f_confidence
            )
            if f is not None and mask is not None:
                idx = np.arange(len(k0))[good][mask.ravel() == 1]
                matches = np.stack([idx, idx], axis=1)
        x = self.read(
            str(q),
            str(db),
            c.image_size,
            c.divisible_by,
            True,
            k0,
            k1,
            matches,
            warp=True,
            conf=conf,
        )
        with torch.no_grad():
            score = self.net(x[None].cuda())
        return float(torch.softmax(score, dim=1)[0, 1])


# Analysis


def auroc(score: np.ndarray, y: np.ndarray) -> float:
    """Probability that a random right fix scores above a random wrong one."""
    pos, neg = score[y == 1], score[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    greater = (pos[:, None] > neg[None, :]).sum() + 0.5 * (
        pos[:, None] == neg[None, :]
    ).sum()
    return float(greater / (len(pos) * len(neg)))


def outcome(rows: list[dict], query_floor: int) -> str:
    """Label of the chosen fix (most inliers): right, wrong_place,
    wrong_floor, none, or unknown (no truth)."""
    if not rows:
        return "none"
    best = max(rows, key=lambda r: r["fix"].inliers)
    if best["y"] is None:
        return "unknown"
    if best["fix"].floor != query_floor:
        return "wrong_floor"
    return "right" if best["y"] == 1.0 else "wrong_place"


def table(
    per_query: list[list[dict]],
    floors: list[int],
    acfg,
    gate=None,
    judged: np.ndarray | None = None,
) -> dict:
    """Outcome rates; ``gate`` keeps a fix. ``judged`` fixes the queries with
    known truth (the plain localizer's), so every gate is read on one set."""
    outs = [
        outcome([r for r in rows if gate is None or gate(r)], f)
        for rows, f in zip(per_query, floors, strict=True)
    ]
    known = np.array([o != "unknown" for o in outs]) if judged is None else judged
    returned = known & np.array(
        [o in ("right", "wrong_place", "wrong_floor") for o in outs]
    )
    rng = np.random.default_rng(acfg.seed)

    def rate(name, den):
        num = den & np.array([o in name for o in outs])
        lo, hi = ratio_ci(num, den, acfg.bootstrap_block, acfg.bootstrap_samples, rng)
        return {
            "count": int(num.sum()),
            "rate": float(num[den].mean()) if den.any() else None,
            "ci95": [lo, hi],
        }

    return {
        "queries_with_truth": int(known.sum()),
        "localized": float(returned[known].mean()),
        "wrong_floor": rate(("wrong_floor",), returned),
        "wrong_place": rate(("wrong_place",), returned),
        "misleading": rate(("wrong_floor", "wrong_place"), returned),
    }


def inlier_gate_like(per_query, floors, acfg, judged, localized: float) -> dict:
    """The plain inlier threshold that localizes about as many queries as a
    doppelganger gate, and its table: the fair comparison for that gate."""
    values = sorted({r["fix"].inliers for rows in per_query for r in rows})
    best = None
    for k in values:
        tab = table(
            per_query, floors, acfg, lambda r, k=k: r["fix"].inliers >= k, judged
        )
        if best is None or abs(tab["localized"] - localized) < abs(
            best[1]["localized"] - localized
        ):
            best = (k, tab)
    return {"min_inliers": best[0], **best[1]}


def cross_validated_auroc(rows: list[dict], sessions: list[str], cols) -> float:
    """AUROC of a logistic score on ``cols`` fitted on the other session."""
    from beliefnav_core.calibration import LogisticCalibrator

    x = np.array([[c(r) for c in cols] for r in rows])
    y = np.array([r["y"] for r in rows])
    s = np.array(sessions)
    score = np.zeros(len(rows))
    for test in sorted(set(sessions)):
        tr = s != test
        cal = LogisticCalibrator.fit(x[tr], y[tr])
        score[~tr] = cal.predict(x[~tr])
    return auroc(score, y)


def run(results_path: Path, out: Path, cfg: DoppelgangerConfig) -> dict:
    loc, acfg = LocalizationConfig(), AliasingConfig()
    exp = results_path.parent
    meta = json.loads((exp / "metrics.json").read_text())
    maps = {int(f): Path(p) for f, p in meta["maps"].items()}
    results = read_results(results_path)
    labels = place_labels(results, loc, acfg, None)

    retrieved: dict[tuple[str, int], list[str]] = {}
    for f in maps:
        for line in (exp / f"pairs_floor{f}.txt").read_text().splitlines():
            q, db = line.split()
            retrieved.setdefault((q, f), []).append(db)
    map_images = {
        f: next((p / "stages/keyframes/images").iterdir()) for f, p in maps.items()
    }

    # Rows per query, in E-06-04's order, labelled against the replay truth.
    rows_of: dict[int, list[dict]] = {}
    for s in sorted({r.session for r in results}):
        idx = sorted(
            (i for i, r in enumerate(results) if r.session == s),
            key=lambda i: results[i].t_ns,
        )
        rs = [results[i] for i in idx]
        truth = truth_alignments(rs, [labels[i] for i in idx], loc, acfg)
        for row in fix_rows(rs, truth, dict.fromkeys(maps, 0.0), loc, acfg):
            rows_of.setdefault(idx[row["k"]], []).append(row)

    out.mkdir(parents=True, exist_ok=True)
    cache_path = out / "probabilities.jsonl"
    cache = {}
    if cache_path.exists():
        for line in cache_path.read_text().splitlines():
            d = json.loads(line)
            cache[(d["query"], d["db"])] = d["p"]
    checker = None
    with cache_path.open("a") as fh:
        for i, r in enumerate(results):
            for row in rows_of.get(i, []):
                f = row["fix"].floor
                dbs = retrieved.get((r.query, f), [])[: cfg.pairs_per_fix]
                ps = []
                for db in dbs:
                    key = (r.query, f"{f}/{db}")
                    if key not in cache:
                        checker = checker or Checker(cfg)
                        cache[key] = checker.same_place(
                            exp / "images" / r.query, map_images[f] / db
                        )
                        fh.write(
                            json.dumps({"query": key[0], "db": key[1], "p": cache[key]})
                            + "\n"
                        )
                        fh.flush()
                    ps.append(cache[key])
                row["p_same"] = max(ps) if ps else 0.0

    per_query = [rows_of.get(i, []) for i in range(len(results))]
    floors = [r.floor for r in results]
    labelled = [row for rows in per_query for row in rows if row["y"] is not None]
    y = np.array([row["y"] for row in labelled])
    p = np.array([row["p_same"] for row in labelled])
    inl = np.array([row["fix"].inliers for row in labelled], float)
    wrong_floor = np.array([row["fix"].floor != results[0].floor for row in labelled])
    plain = table(per_query, floors, acfg)
    judged = np.array(
        [
            outcome(rows, f) != "unknown"
            for rows, f in zip(per_query, floors, strict=True)
        ]
    )
    gated = {
        str(t): table(per_query, floors, acfg, lambda r, t=t: r["p_same"] >= t, judged)
        for t in cfg.thresholds
    }
    sessions = [
        results[i].session
        for i, rows in enumerate(per_query)
        for r in rows
        if r["y"] is not None
    ]
    log_inliers = lambda r: math.log(r["fix"].inliers)  # noqa: E731
    p_same = lambda r: r["p_same"]  # noqa: E731
    doc = {
        "configs": {
            "doppelganger": cfg.model_dump(mode="json"),
            "localization": loc.model_dump(mode="json"),
            "aliasing": acfg.model_dump(mode="json"),
        },
        "fixes": {
            "labelled": len(labelled),
            "right": int(y.sum()),
            "auroc_doppelganger": auroc(p, y),
            "auroc_inliers": auroc(inl, y),
            "auroc_cv_inliers": cross_validated_auroc(
                labelled, sessions, [log_inliers]
            ),
            "auroc_cv_inliers_and_doppelganger": cross_validated_auroc(
                labelled, sessions, [log_inliers, p_same]
            ),
            "p_same_median": {
                "right": float(np.median(p[y == 1])),
                "wrong_place": float(np.median(p[(y == 0) & ~wrong_floor])),
                "wrong_floor": float(np.median(p[wrong_floor])),
            },
        },
        "plain": plain,
        "gated": gated,
        "inlier_gate_at_same_localized": {
            t: inlier_gate_like(per_query, floors, acfg, judged, g["localized"])
            for t, g in gated.items()
        },
    }
    (out / "metrics.json").write_text(json.dumps(doc, indent=2) + "\n")
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--results",
        type=Path,
        default=data_root() / "experiments" / "E-06-04" / "results.jsonl",
    )
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    doc = run(args.results.expanduser(), args.out.expanduser(), DoppelgangerConfig())
    print(json.dumps({k: doc[k] for k in ("fixes", "plain", "gated")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
