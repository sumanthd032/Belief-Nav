"""AprilTag checkpoints for the registration measurement (S10.7, P4.5,
NFR-ACC-02, D-0166).

``sheets`` writes a printable PDF: a placement page, then one A4 page per
tag with the black square at ``tag_size_m``. Print at 100% (no "fit to
page") and check the square with a ruler before the walk.

``survey`` finds each tag's pose in M from the survey sessions: every sharp
view of a tag is solved for the tag in the camera (IPPE on the square), and
carried into M through the session's ARCore pose and one heading and offset
of ARCore onto the session's own server answers (``session_fixes`` output).
A tag's pose is the median centre and the chordal mean rotation of its
views; the spread of the views and the agreement between sessions of the
same tag measure how well it is known.

Run from ``server/``:
    uv run python -m beliefnav_eval.apriltags sheets --out DIR
    uv run --group gpu python -m beliefnav_eval.apriltags survey \\
        --fixes FIXES_DIR --out DIR SESSION_DIR...
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from beliefnav_core.config import RegistrationConfig
from beliefnav_core.paths import data_root

A4_MM = (210.0, 297.0)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FAMILIES = {"tag36h11": "DICT_APRILTAG_36h11"}


def tag_bits(cfg: RegistrationConfig, tag_id: int) -> np.ndarray:
    """The tag as a square array of 0 (black) and 255 (white), black border
    included: one cell per pixel."""
    import cv2

    d = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, FAMILIES[cfg.tag_family]))
    cells = d.markerSize + 2
    return cv2.aruco.generateImageMarker(d, tag_id, cells)


def _mm(cfg: RegistrationConfig, mm: float) -> int:
    return round(mm / 25.4 * cfg.print_dpi)


def _font(cfg: RegistrationConfig, mm: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT, _mm(cfg, mm))


def anchors(vdir: Path) -> dict[str, dict]:
    ta = json.loads((vdir / "text_anchors.json").read_text())
    return {a["id"]: a for a in ta["anchors"]}


def tag_page(cfg: RegistrationConfig, tag_id: int, plate: str) -> Image.Image:
    w, h = _mm(cfg, A4_MM[0]), _mm(cfg, A4_MM[1])
    page = Image.new("L", (w, h), 255)
    bits = tag_bits(cfg, tag_id)
    side = _mm(cfg, cfg.tag_size_m * 1000.0)
    tag = Image.fromarray(bits).resize((side, side), Image.NEAREST)
    x0, y0 = (w - side) // 2, _mm(cfg, 40.0)
    page.paste(tag, (x0, y0))
    draw = ImageDraw.Draw(page)
    y = y0 + side + _mm(cfg, 15.0)
    mm = cfg.tag_size_m * 1000.0
    lines = [
        (f"BeliefNav checkpoint {tag_id}", 9.0),
        (
            f"{cfg.tag_family}, id {tag_id}, black square {mm:.0f} mm",
            4.5,
        ),
        (f"Hold by the door plate {plate}:", 4.5),
        ("sheet's TOP edge just under the plate,", 4.5),
        ("sheet's side edge on the door frame, flat on the wall.", 4.5),
        ("Do not cover or bend the black square.", 4.5),
    ]
    for text, size in lines:
        draw.text((_mm(cfg, 20.0), y), text, fill=0, font=_font(cfg, size))
        y += _mm(cfg, size * 1.6)
    return page


def placement_page(cfg: RegistrationConfig, plates: dict[str, dict]) -> Image.Image:
    w, h = _mm(cfg, A4_MM[0]), _mm(cfg, A4_MM[1])
    page = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(page)
    y = _mm(cfg, 20.0)
    mm = cfg.tag_size_m * 1000.0
    lines = [
        ("BeliefNav AR checkpoints, floor 5 (S10.7)", 7.0),
        ("Print every page at 100% (actual size). Measure the black", 4.2),
        (
            f"square: it must be {mm:.0f} mm. Same sheets on both walks.",
            4.2,
        ),
        ("", 4.2),
    ]
    for tag_id, plate_id in cfg.checkpoints:
        a = plates.get(plate_id, {})
        lines.append((f"Tag {tag_id}: door plate '{a.get('text_raw', plate_id)}'", 4.6))
    lines += [
        ("", 4.2),
        ("At each plate: one person holds the sheet (top edge under", 4.2),
        ("the plate, side edge on the door frame); the phone films it", 4.2),
        ("from about 2 m for 5 s, walking a small arc left to right,", 4.2),
        ("and taps a POI note 'tag N'. Then move on.", 4.2),
    ]
    for text, size in lines:
        draw.text((_mm(cfg, 15.0), y), text, fill=0, font=_font(cfg, size))
        y += _mm(cfg, size * 1.6)
    return page


def sheets(cfg: RegistrationConfig, vdir: Path, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    plates = anchors(vdir)
    pages = [placement_page(cfg, plates)] + [
        tag_page(cfg, i, plates.get(p, {}).get("text_raw", p))
        for i, p in cfg.checkpoints
    ]
    pdf = out / "beliefnav_tags.pdf"
    pages[0].save(
        pdf, save_all=True, append_images=pages[1:], resolution=float(cfg.print_dpi)
    )
    return pdf


def tag_object_points(size_m: float) -> np.ndarray:
    """Corners of the black square in the tag frame (x right, y up, z out of
    the sheet), in the detector's order: top left, top right, bottom right,
    bottom left."""
    h = size_m / 2.0
    return np.array([[-h, h, 0.0], [h, h, 0.0], [h, -h, 0.0], [-h, -h, 0.0]])


def detector(cfg: RegistrationConfig):
    import cv2

    return cv2.aruco.ArucoDetector(
        cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, FAMILIES[cfg.tag_family]))
    )


def tag_in_camera(
    corners: np.ndarray, k: tuple[float, float, float, float], cfg: RegistrationConfig
) -> tuple[np.ndarray, float] | None:
    """T_{Ccv<-Tag} from the four corner pixels, and the mean corner
    reprojection error in pixels."""
    import cv2

    obj = tag_object_points(cfg.tag_size_m)
    kmat = np.array([[k[0], 0, k[2]], [0, k[1], k[3]], [0, 0, 1.0]])
    img = np.asarray(corners, float).reshape(4, 2)
    ok, rvec, tvec = cv2.solvePnP(obj, img, kmat, None, flags=cv2.SOLVEPNP_IPPE_SQUARE)
    if not ok:
        return None
    proj, _ = cv2.projectPoints(obj, rvec, tvec, kmat, None)
    err = float(np.linalg.norm(proj.reshape(4, 2) - img, axis=1).mean())
    t = np.eye(4)
    t[:3, :3] = cv2.Rodrigues(rvec)[0]
    t[:3, 3] = tvec.ravel()
    return t, err


def session_alignment(rows: list[dict], cfg: RegistrationConfig) -> dict | None:
    """T_{M<-A} of one session: a heading and offset of ARCore onto its top
    answers on the right floor (RANSAC, then least squares on the inliers)."""
    from beliefnav_core import frames as fr
    from beliefnav_map.aliasing import fit_heading
    from beliefnav_map.join import fit_yaw

    pa, pm = [], []
    for r in rows:
        h = r["hypotheses"][0] if r["hypotheses"] else None
        if (
            h is None
            or h["floor"] != r["floor_from_height"]
            or h["p_correct"] < cfg.survey_min_p_correct
        ):
            continue
        pa.append(fr.cv_from_gl(np.asarray(r["T_A_Cgl"]).reshape(4, 4))[:3, 3])
        pm.append(np.asarray(h["T_M_Ccv"])[:3, 3])
    if len(pa) < cfg.survey_align_min_support:
        return None
    pa, pm = np.array(pa), np.array(pm)
    _, _, ok = fit_heading(
        pa,
        pm,
        cfg.survey_align_tol_m,
        cfg.survey_align_iterations,
        np.random.default_rng(cfg.seed),
    )
    if ok.sum() < cfg.survey_align_min_support:
        return None
    t_ma = fit_yaw(pa[ok], pm[ok])
    res = np.linalg.norm(pa[ok] @ t_ma[:3, :3].T + t_ma[:3, 3] - pm[ok], axis=1)
    return {
        "T_M_A": t_ma,
        "answers": len(pa),
        "support": int(ok.sum()),
        "residual_median_m": float(np.median(res)),
    }


def mean_rotation(rs: list[np.ndarray]) -> np.ndarray:
    """Chordal mean: the rotation nearest the sum of the matrices."""
    u, _, vt = np.linalg.svd(np.sum(rs, axis=0))
    d = np.diag([1.0, 1.0, np.sign(np.linalg.det(u @ vt))])
    return u @ d @ vt


def summarize_tag(views: list[dict]) -> dict:
    c = np.array([v["centre"] for v in views])
    centre = np.median(c, axis=0)
    rot = mean_rotation([np.asarray(v["R_M_Tag"]) for v in views])
    d = np.linalg.norm(c - centre, axis=1)
    per_session = {}
    for s in sorted({v["session"] for v in views}):
        cs = np.array([v["centre"] for v in views if v["session"] == s])
        per_session[s] = {"views": len(cs), "centre": np.median(cs, axis=0).tolist()}
    t = np.eye(4)
    t[:3, :3] = rot
    t[:3, 3] = centre
    return {
        "T_M_Tag": t.tolist(),
        "centre": centre.tolist(),
        "normal": rot[:, 2].tolist(),
        "views": len(views),
        "spread_median_m": float(np.median(d)),
        "spread_p90_m": float(np.percentile(d, 90)),
        "sessions": per_session,
    }


def survey(
    cfg: RegistrationConfig,
    fixes_dir: Path,
    sessions: list[Path],
    vdir: Path,
    out: Path,
) -> dict:
    import cv2

    from beliefnav_core import frames as fr
    from beliefnav_eval.session_fixes import load_session

    fixes = [
        json.loads(line)
        for line in (fixes_dir / "fixes.jsonl").read_text().splitlines()
        if line.strip()
    ]
    plates = anchors(vdir)
    det = detector(cfg)
    wanted = {i for i, _ in cfg.checkpoints}
    views: list[dict] = []
    aligns: dict[str, dict | None] = {}
    for sdir in sessions:
        meta, frames, _ = load_session(sdir)
        sid = meta["session_id"]
        al = session_alignment([r for r in fixes if r["session"] == sid], cfg)
        aligns[sid] = al and {k: v for k, v in al.items() if k != "T_M_A"}
        if al is None:
            continue
        for r in frames:
            if not r.get("image") or r.get("tracking") != "TRACKING":
                continue
            gray = cv2.imread(str(sdir / "images" / r["image"]), cv2.IMREAD_GRAYSCALE)
            if gray is None:
                continue
            corners, ids, _ = det.detectMarkers(gray)
            if ids is None:
                continue
            k = r["image_intrinsics"]
            intr = (k["fx"], k["fy"], k["cx"], k["cy"])
            t_m_ccv = al["T_M_A"] @ fr.cv_from_gl(
                np.asarray(r["T_A_Cgl"]).reshape(4, 4)
            )
            for cs, i in zip(corners, ids.ravel(), strict=True):
                if int(i) not in wanted:
                    continue
                c4 = cs.reshape(4, 2)
                side = float(
                    np.mean(np.linalg.norm(c4 - np.roll(c4, 1, axis=0), axis=1))
                )
                if side < cfg.survey_min_side_px:
                    continue
                sol = tag_in_camera(c4, intr, cfg)
                if sol is None or sol[1] > cfg.survey_max_reproj_px:
                    continue
                t_m_tag = t_m_ccv @ sol[0]
                views.append(
                    {
                        "session": sid,
                        "t_ns": r["t_ns"],
                        "tag": int(i),
                        "side_px": side,
                        "reproj_px": sol[1],
                        "range_m": float(np.linalg.norm(sol[0][:3, 3])),
                        "centre": t_m_tag[:3, 3].tolist(),
                        "R_M_Tag": t_m_tag[:3, :3].tolist(),
                    }
                )
    out.mkdir(parents=True, exist_ok=True)
    (out / "views.jsonl").write_text("".join(json.dumps(v) + "\n" for v in views))
    tags: dict = {}
    for tag_id, plate_id in cfg.checkpoints:
        vs = [v for v in views if v["tag"] == tag_id]
        if not vs:
            tags[str(tag_id)] = {"plate": plate_id, "views": 0}
            continue
        t = summarize_tag(vs)
        plate = plates.get(plate_id)
        if plate is not None:
            off = np.asarray(t["centre"]) - np.asarray(plate["xyz"])
            n = np.asarray(plate["normal"], float)
            t["plate_offset_m"] = float(np.linalg.norm(off))
            t["plate_below_m"] = float(-off[1])
            t["plate_out_of_wall_m"] = float(off @ n)
            t["normal_vs_plate_deg"] = float(
                np.degrees(np.arccos(np.clip(np.asarray(t["normal"]) @ n, -1.0, 1.0)))
            )
        tags[str(tag_id)] = {"plate": plate_id, **t}
    doc = {
        "config": cfg.model_dump(mode="json"),
        "map": str(vdir),
        "fixes": str(fixes_dir),
        "alignments": aligns,
        "tags": tags,
    }
    (out / "tags.json").write_text(json.dumps(doc, indent=1) + "\n")
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheets", help="printable tag sheets (PDF)")
    s.add_argument(
        "--map",
        type=Path,
        default=data_root() / "maps/bmsce_pj/bmsce_pj_v3-ccfe7001",
    )
    s.add_argument("--out", type=Path, default=data_root() / "experiments/s10_tags")
    v = sub.add_parser("survey", help="tag poses in M from survey sessions")
    v.add_argument(
        "--map",
        type=Path,
        default=data_root() / "maps/bmsce_pj/bmsce_pj_v3-ccfe7001",
    )
    v.add_argument("--fixes", type=Path, required=True)
    v.add_argument("--out", type=Path, required=True)
    v.add_argument("sessions", type=Path, nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "sheets":
        print(sheets(RegistrationConfig(), a.map, a.out))
    else:
        doc = survey(RegistrationConfig(), a.fixes, a.sessions, a.map, a.out)
        print(json.dumps({"alignments": doc["alignments"]}, indent=1))
        for k, t in doc["tags"].items():
            print(k, json.dumps({x: y for x, y in t.items() if x != "T_M_Tag"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
