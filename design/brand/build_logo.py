"""Generate the BeliefNav logo files.

The mark is a location pin holding three horizontal bars: a belief over
three floors, where the longest (amber) bar is the most likely floor.
The wordmark is set in Noto Sans Bold and converted to vector paths, so
the SVG files do not depend on installed fonts.

Run from the repository root:
    uv run --no-project --with fonttools==4.66.1 python design/brand/build_logo.py [FONT_PATH]

FONT_PATH defaults to the Fedora location of Noto Sans Bold.
PNG previews are rendered afterwards with ImageMagick (see UX.md).
"""

from __future__ import annotations

import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

OUT = Path(__file__).resolve().parent
DEFAULT_FONT = "/usr/share/fonts/google-noto/NotoSans-Bold.ttf"

# Brand colours (UX.md section 2).
TEAL = "#0B5D73"
TEAL_LIGHT = "#5CC3D6"
AMBER = "#F5A524"
INK = "#12232B"
WHITE = "#FFFFFF"

# Pin geometry on a 512 x 512 canvas: circle centre (256, 210), radius 150,
# tip at (256, 480). Tangent points are where the straight sides meet the arc.
PIN_PATH = "M256 480 L131.3 293.3 A150 150 0 1 1 380.7 293.3 Z"

# Bars: (y, width). Left edge is shared, so the bars read as a small chart.
BAR_X = 166
BAR_H = 36
BARS = [(138, 110), (192, 180), (246, 72)]


def mark_group(pin: str, bar: str, likely: str, bar_opacity: float = 1.0) -> str:
    rects = []
    for i, (y, w) in enumerate(BARS):
        fill = likely if i == 1 else bar
        opacity = 1.0 if i == 1 else bar_opacity
        rects.append(
            f'<rect x="{BAR_X}" y="{y}" width="{w}" height="{BAR_H}" rx="{BAR_H / 2}" '
            f'fill="{fill}" fill-opacity="{opacity}"/>'
        )
    return (
        f'<path d="{PIN_PATH}" fill="{pin}" stroke="{pin}" stroke-width="14" '
        f'stroke-linejoin="round"/>' + "".join(rects)
    )


def text_path(font: TTFont, text: str, x: float, baseline: float, size: float) -> tuple[str, float]:
    """Return an SVG path for `text` and the advance width in output units."""
    glyph_set = font.getGlyphSet()
    cmap = font.getBestCmap()
    scale = size / font["head"].unitsPerEm
    pen = SVGPathPen(glyph_set)
    cursor = 0.0
    for ch in text:
        name = cmap[ord(ch)]
        # Flip y (font units go up, SVG goes down) and move to the pen position.
        tpen = TransformPen(pen, (scale, 0, 0, -scale, x + cursor, baseline))
        glyph_set[name].draw(tpen)
        cursor += glyph_set[name].width * scale
    return pen.getCommands(), cursor


def svg(width: float, height: float, body: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}" role="img" aria-label="{title}">'
        f"<title>{title}</title>{body}</svg>\n"
    )


def write(name: str, content: str) -> None:
    (OUT / name).write_text(content, encoding="utf-8")
    print(f"wrote {name}")


def main() -> None:
    font_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FONT
    font = TTFont(font_path)

    # 1. Mark on its own (light and dark backgrounds).
    write("logo-mark.svg", svg(512, 512, mark_group(TEAL, WHITE, AMBER, 0.9), "BeliefNav"))
    write("logo-mark-dark.svg", svg(512, 512, mark_group(TEAL_LIGHT, INK, AMBER, 0.9), "BeliefNav"))
    write("logo-mark-mono.svg", svg(512, 512, mark_group(INK, WHITE, WHITE, 0.55), "BeliefNav"))

    # 2. App icon: rounded square in teal, white pin, teal and amber bars.
    icon = (
        f'<rect width="512" height="512" rx="112" fill="{TEAL}"/>'
        f'<g transform="translate(56 46) scale(0.78)">{mark_group(WHITE, TEAL, AMBER, 0.55)}</g>'
    )
    write("app-icon.svg", svg(512, 512, icon, "BeliefNav app icon"))

    # Adaptive icon foreground (Android): 108 dp canvas, safe zone 66 dp in the centre.
    fg = f'<g transform="translate(128 112) scale(0.50)">{mark_group(WHITE, TEAL, AMBER, 0.55)}</g>'
    write("adaptive-foreground.svg", svg(512, 512, fg, "BeliefNav adaptive icon foreground"))

    # 3. Lockup: mark plus wordmark ("Belief" in ink, "Nav" in teal).
    size = 168
    baseline = 318
    x0 = 540
    belief, w1 = text_path(font, "Belief", x0, baseline, size)
    nav, w2 = text_path(font, "Nav", x0 + w1, baseline, size)
    width = x0 + w1 + w2 + 40
    for name, ink, teal, pin in (
        ("logo-lockup.svg", INK, TEAL, TEAL),
        ("logo-lockup-dark.svg", WHITE, TEAL_LIGHT, TEAL_LIGHT),
    ):
        bar = WHITE if pin == TEAL else INK
        body = (
            f'<g transform="translate(16 0)">{mark_group(pin, bar, AMBER, 0.9)}</g>'
            f'<path d="{belief}" fill="{ink}"/><path d="{nav}" fill="{teal}"/>'
        )
        write(name, svg(width, 512, body, "BeliefNav"))


if __name__ == "__main__":
    main()
