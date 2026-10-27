"""Top-down plan of one floor from a published client bundle: the navigation
graph, stairs, lifts, doors and the places a visitor can ask for.

Run from the server workspace (it pins matplotlib):
    cd server && uv run python ../report/scripts/floor_plan.py BUNDLE_DIR --floor 5
BUNDLE_DIR holds nav_graph.json and poi_public.json (the phone's "Copy the
map files to reports" export, or a published version's bundle).
"""

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent.parent / "figures" / "plots"
TEAL, AMBER, INK, GREY = "#0B5D73", "#F5A524", "#12232B", "#9aa6ab"
FLOOR = "#e3eef1"
# Corridors are drawn this wide under the graph, so the plan reads as a floor.
CORRIDOR_M = 2.8
STAIRS, LIFT = "#c0392b", "#2f6db3"
GRID_M = 10.0


def corridor_angle(nodes: dict, edges: list) -> float:
    """The rotation that lays the corridors along the axes: the length-weighted
    mode of the edge directions, folded into 0 to 90 degrees."""
    hist: Counter = Counter()
    for e in edges:
        a, b = nodes.get(e["u"]), nodes.get(e["v"])
        if not a or not b:
            continue
        dx, dz = b[0] - a[0], b[1] - a[1]
        deg = math.degrees(math.atan2(dz, dx)) % 90.0
        hist[round(deg)] += math.hypot(dx, dz)
    return math.radians(hist.most_common(1)[0][0]) if hist else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle", type=Path)
    ap.add_argument("--floor", type=int, default=5)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    graph = json.loads((args.bundle / "nav_graph.json").read_text())
    places = json.loads((args.bundle / "poi_public.json").read_text())["places"]
    raw = {n["id"]: n for n in graph["nodes"] if n["floor"] == args.floor}
    xz = {i: (n["xyz"][0], n["xyz"][2]) for i, n in raw.items()}
    edges = [e for e in graph["edges"] if e["u"] in xz and e["v"] in xz]
    th = -corridor_angle(xz, edges)
    c, s = math.cos(th), math.sin(th)
    pos = {i: (c * x - s * z, s * x + c * z) for i, (x, z) in xz.items()}

    xs, ys = zip(*pos.values(), strict=True)
    pad = 3.0
    fig, ax = plt.subplots(figsize=(7.2, 6.0))
    ax.set_xlim(min(xs) - pad, max(xs) + pad)
    ax.set_ylim(min(ys) - pad, max(ys) + pad)
    ax.set_aspect("equal")
    fig.canvas.draw()
    # Points per metre on the drawn axes, to give the corridor band its width.
    bbox = ax.get_window_extent()
    per_m = bbox.width / (ax.get_xlim()[1] - ax.get_xlim()[0]) * 72 / fig.dpi
    for e in edges:
        (x0, y0), (x1, y1) = pos[e["u"]], pos[e["v"]]
        ax.plot(
            [x0, x1],
            [y0, y1],
            color=FLOOR,
            lw=CORRIDOR_M * per_m,
            solid_capstyle="round",
            zorder=1,
        )
    for e in edges:
        (x0, y0), (x1, y1) = pos[e["u"]], pos[e["v"]]
        ax.plot(
            [x0, x1], [y0, y1], color=TEAL, lw=1.6, solid_capstyle="round", zorder=2
        )

    def nodes_of(kind: str) -> list:
        return [pos[i] for i, n in raw.items() if n["kind"] == kind]

    def scatter(pts: list, **kw) -> None:
        if pts:
            ax.scatter(*zip(*pts, strict=True), **kw)

    rooms = [
        pos[p["nav_node"]]
        for p in places
        if p["floor"] == args.floor and p["kind"] == "ROOM" and p.get("nav_node") in pos
    ]
    other = [
        pos[p["nav_node"]]
        for p in places
        if p["floor"] == args.floor and p["kind"] != "ROOM" and p.get("nav_node") in pos
    ]
    scatter(
        nodes_of("DOOR"),
        s=22,
        color=INK,
        marker="D",
        linewidths=0,
        zorder=3,
        label="Door",
    )
    scatter(
        rooms,
        s=26,
        color=TEAL,
        edgecolors="white",
        linewidths=0.6,
        zorder=4,
        label=f"Room ({len(rooms)})",
    )
    scatter(
        other,
        s=26,
        color=AMBER,
        edgecolors=INK,
        linewidths=0.4,
        zorder=4,
        label=f"Other place ({len(other)})",
    )
    scatter(
        nodes_of("STAIRS"), s=46, color=STAIRS, marker="s", zorder=5, label="Stairs"
    )
    scatter(nodes_of("LIFT"), s=56, color=LIFT, marker="^", zorder=5, label="Lift")

    ax.set_xticks(
        [
            x
            for x in range(-200, 201, int(GRID_M))
            if min(xs) - pad <= x <= max(xs) + pad
        ]
    )
    ax.set_yticks(
        [
            y
            for y in range(-200, 201, int(GRID_M))
            if min(ys) - pad <= y <= max(ys) + pad
        ]
    )
    ax.tick_params(labelbottom=False, labelleft=False, length=0)
    ax.grid(color="#e6ecee", lw=0.8, zorder=0)
    for side in ax.spines.values():
        side.set_visible(False)
    total = sum(math.dist(pos[e["u"]], pos[e["v"]]) for e in edges)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.02),
        ncol=5,
        frameon=False,
        fontsize=8,
        handletextpad=0.3,
        columnspacing=1.2,
    )
    ax.text(
        1.0,
        1.01,
        f"grid {GRID_M:.0f} m, {len(raw)} graph nodes, {total:.0f} m of corridor",
        transform=ax.transAxes,
        ha="right",
        fontsize=8,
        color="#5f6b71",
    )
    out = args.out or OUT / f"floor{args.floor}_plan.pdf"
    fig.savefig(out, bbox_inches="tight")
    print(out, graph.get("map_version"))


if __name__ == "__main__":
    main()
