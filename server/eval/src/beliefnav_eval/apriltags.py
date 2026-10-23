"""AprilTag checkpoints for the registration measurement (S10.7, P4.5,
NFR-ACC-02, D-0166).

``sheets`` writes a printable PDF: a placement page, then one A4 page per
tag with the black square at ``tag_size_m``. Print at 100% (no "fit to
page") and check the square with a ruler before the walk.

Run from ``server/``:
    uv run python -m beliefnav_eval.apriltags sheets --out DIR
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
    a = ap.parse_args(argv)
    print(sheets(RegistrationConfig(), a.map, a.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
