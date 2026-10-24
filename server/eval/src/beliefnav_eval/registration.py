"""AR registration error at the AprilTag checkpoints (S10.7, P4.5,
NFR-ACC-02, docs/09 §3.1).

For every frame of a registration session in which a checkpoint tag is
seen while the guidance is committed: the tag's pose in the camera from its
corners (PnP), against the system's prediction ``T_{C<-M} * tag_M``, where
``T_{M<-A}`` is the alignment the guidance is drawn with (``render_T_M_A`` of
the newest decision event) and ``tag_M`` the surveyed pose
(``apriltags survey``). The error is the distance between the two tag
centres, in metres; the report gives the median and p90 over all views and
per tag, against NFR-ACC-02, with the survey spread of each tag beside it
(D-0166: the tags are held by hand).

The decisions come from the app's study log on the final visit, or from
``session_replay`` (``SESSION.decisions.jsonl``) on a recorded session.

Run from ``server/``:
    uv run --group gpu python -m beliefnav_eval.registration \\
        --survey SURVEY_DIR/tags.json --out DIR \\
        SESSION_DIR:DECISIONS.jsonl ...
"""

from __future__ import annotations

import argparse
import bisect
import json
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import RegistrationConfig


def load_survey(path: Path) -> dict[int, dict]:
    doc = json.loads(path.read_text())
    return {
        int(k): {**t, "T_M_Tag": np.asarray(t["T_M_Tag"])}
        for k, t in doc["tags"].items()
        if t.get("views")
    }


def load_decisions(path: Path) -> tuple[list[int], list[np.ndarray | None]]:
    """Decision times and, per decision, the drawn T_{M<-A} (None while not
    committed)."""
    ts, poses = [], []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        if d.get("type") != "decision":
            continue
        r = d.get("render_T_M_A")
        ts.append(int(d["t_ns"]))
        poses.append(
            None
            if r is None
            else fr.pose4_to_matrix([r["tx"], r["ty"], r["tz"], r["yaw"]])
        )
    order = np.argsort(ts, kind="stable")
    return [ts[i] for i in order], [poses[i] for i in order]


def drawn_at(
    t_ns: int, ts: list[int], poses: list[np.ndarray | None], max_age_s: float
) -> np.ndarray | None:
    i = bisect.bisect_right(ts, t_ns) - 1
    if i < 0 or (t_ns - ts[i]) / 1e9 > max_age_s:
        return None
    return poses[i]


def view_error(
    t_c_tag: np.ndarray, t_m_a: np.ndarray, t_a_ccv: np.ndarray, t_m_tag: np.ndarray
) -> float:
    """Distance between the tag centre seen in the camera and the tag centre
    the system predicts in the camera, in metres."""
    t_c_m = fr.se3_inverse(t_m_a @ t_a_ccv)
    predicted = fr.transform_point(t_c_m, t_m_tag[:3, 3])
    return float(np.linalg.norm(predicted - t_c_tag[:3, 3]))


def stats(errs: list[float]) -> dict:
    if not errs:
        return {"views": 0, "median_m": None, "p90_m": None}
    return {
        "views": len(errs),
        "median_m": float(np.median(errs)),
        "p90_m": float(np.percentile(errs, 90)),
    }


def measure(
    cfg: RegistrationConfig,
    survey: dict[int, dict],
    runs: list[tuple[Path, Path]],
    out: Path,
) -> dict:
    import cv2

    from beliefnav_eval.apriltags import detector, tag_in_camera
    from beliefnav_eval.session_fixes import load_session

    det = detector(cfg)
    views: list[dict] = []
    seen_uncommitted = 0
    for sdir, dpath in runs:
        meta, frames, _ = load_session(sdir)
        ts, poses = load_decisions(dpath)
        for f in frames:
            if not f.get("image") or f.get("tracking") != "TRACKING":
                continue
            gray = cv2.imread(str(sdir / "images" / f["image"]), cv2.IMREAD_GRAYSCALE)
            if gray is None:
                continue
            corners, ids, _ = det.detectMarkers(gray)
            if ids is None:
                continue
            k = f["image_intrinsics"]
            for cs, i in zip(corners, ids.ravel(), strict=True):
                if int(i) not in survey:
                    continue
                c4 = cs.reshape(4, 2)
                side = float(
                    np.mean(np.linalg.norm(c4 - np.roll(c4, 1, axis=0), axis=1))
                )
                if side < cfg.survey_min_side_px:
                    continue
                sol = tag_in_camera(c4, (k["fx"], k["fy"], k["cx"], k["cy"]), cfg)
                if sol is None or sol[1] > cfg.survey_max_reproj_px:
                    continue
                t_m_a = drawn_at(
                    f["t_ns"], ts, poses, cfg.registration_max_decision_age_s
                )
                if t_m_a is None:
                    seen_uncommitted += 1
                    continue
                t_a = fr.cv_from_gl(np.asarray(f["T_A_Cgl"]).reshape(4, 4))
                views.append(
                    {
                        "session": meta["session_id"],
                        "t_ns": f["t_ns"],
                        "tag": int(i),
                        "range_m": float(np.linalg.norm(sol[0][:3, 3])),
                        "error_m": view_error(
                            sol[0], t_m_a, t_a, survey[int(i)]["T_M_Tag"]
                        ),
                    }
                )
    out.mkdir(parents=True, exist_ok=True)
    (out / "views.jsonl").write_text("".join(json.dumps(v) + "\n" for v in views))
    pooled = stats([v["error_m"] for v in views])
    per_tag = {
        str(t): {
            **stats([v["error_m"] for v in views if v["tag"] == t]),
            "survey_spread_median_m": survey[t].get("spread_median_m"),
        }
        for t in sorted(survey)
    }
    tag_medians = [s["median_m"] for s in per_tag.values() if s["median_m"] is not None]
    doc = {
        "config": cfg.model_dump(mode="json"),
        "runs": [[str(a), str(b)] for a, b in runs],
        "views_while_not_committed": seen_uncommitted,
        "pooled": pooled,
        "per_tag": per_tag,
        "tags_measured": len(tag_medians),
        "median_of_tag_medians_m": float(np.median(tag_medians))
        if tag_medians
        else None,
        "nfr_acc_02": {
            "target_median_m": cfg.target_median_m,
            "target_p90_m": cfg.target_p90_m,
            "pass": (
                pooled["median_m"] is not None
                and pooled["median_m"] <= cfg.target_median_m
                and pooled["p90_m"] <= cfg.target_p90_m
            ),
        },
    }
    (out / "registration.json").write_text(json.dumps(doc, indent=1) + "\n")
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--survey", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("runs", nargs="+", help="SESSION_DIR:DECISIONS_JSONL")
    a = ap.parse_args(argv)
    runs = [tuple(Path(x) for x in r.split(":", 1)) for r in a.runs]
    cfg = RegistrationConfig()
    doc = measure(cfg, load_survey(a.survey), runs, a.out)
    print(json.dumps({k: v for k, v in doc.items() if k != "config"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
