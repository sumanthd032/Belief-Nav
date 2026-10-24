"""Navigation graph extraction (S7.7, P2.5; docs/08 §7).

Per floor, in M:
1. Walkable mask: a 0.10 m grid of the cells within 0.45 m of the walked
   paths (consecutive keyframes of a session joined by straight lines),
   closed and with small holes filled.
2. Skeleton of the mask, traced into a graph: junction and end pixels
   become nodes, the pixel chains between them edges. Short dead-end
   branches are pruned, edges are simplified (Douglas-Peucker, 0.3 m) and
   subdivided so nodes are at most 5 m apart.
3. Attachments: lift doors, staircase doors, POI taps and room plates join
   the nearest corridor edge, which is split at the foot of the
   perpendicular.
4. Edge attributes: length, width (twice the smallest distance to the mask
   edge along the edge), accessibility from the width.

Stairs edges join the stair nodes of a bridge session's start and end taps
(``accessible = false``). Lift doors stacked across floors get lift edges,
only between floors ``lift_floor_step`` apart: the PJ floors 5 and 6 share no
lift (D-0101).
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import numpy as np

from beliefnav_core.config import NavGraphConfig, RoutingConfig
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m

# Grid and mask.


@dataclass
class Grid:
    mask: np.ndarray  # bool, rows along +z, columns along +x
    origin_x: float  # x of the top-left cell corner
    origin_z: float
    cell: float

    def to_cell(self, xz: np.ndarray) -> np.ndarray:
        """(row, col) floats of points (x, z)."""
        xz = np.atleast_2d(xz)
        return np.c_[(xz[:, 1] - self.origin_z), (xz[:, 0] - self.origin_x)] / self.cell

    def to_xz(self, rc: np.ndarray) -> np.ndarray:
        rc = np.atleast_2d(rc)
        return np.c_[
            self.origin_x + (rc[:, 1] + 0.5) * self.cell,
            self.origin_z + (rc[:, 0] + 0.5) * self.cell,
        ]


def _draw(mask: np.ndarray, a: np.ndarray, b: np.ndarray) -> None:
    n = int(max(abs(b - a).max(), 1)) * 2 + 1
    for t in np.linspace(0.0, 1.0, n):
        r, c = np.floor(a + t * (b - a)).astype(int)
        if 0 <= r < mask.shape[0] and 0 <= c < mask.shape[1]:
            mask[r, c] = True


def walkable(paths: list[np.ndarray], cfg: NavGraphConfig) -> Grid:
    """``paths``: per walk, the camera positions (x, z) in order."""
    from skimage import morphology

    pts = np.vstack([p for p in paths if len(p)])
    margin = cfg.path_dilation_m + 2 * cfg.cell_m
    lo = pts.min(0) - margin
    hi = pts.max(0) + margin
    shape = (
        math.ceil((hi[1] - lo[1]) / cfg.cell_m),
        math.ceil((hi[0] - lo[0]) / cfg.cell_m),
    )
    grid = Grid(np.zeros(shape, dtype=bool), float(lo[0]), float(lo[1]), cfg.cell_m)
    for p in paths:
        rc = grid.to_cell(p)
        for i in range(len(rc)):
            if i and np.linalg.norm(p[i] - p[i - 1]) <= cfg.max_path_gap_m:
                _draw(grid.mask, rc[i - 1], rc[i])
            else:
                _draw(grid.mask, rc[i], rc[i])
    grid.mask = morphology.dilation(
        grid.mask, morphology.disk(round(cfg.path_dilation_m / cfg.cell_m))
    )
    grid.mask = morphology.closing(
        grid.mask, morphology.disk(max(1, round(cfg.closing_m / cfg.cell_m)))
    )
    grid.mask = morphology.remove_small_holes(
        grid.mask, max_size=round(cfg.min_hole_m2 / cfg.cell_m**2)
    )
    return grid


# Skeleton to graph.

_NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _neighbours(skel: np.ndarray, r: int, c: int) -> list[tuple[int, int]]:
    h, w = skel.shape
    return [
        (r + dr, c + dc)
        for dr, dc in _NB
        if 0 <= r + dr < h and 0 <= c + dc < w and skel[r + dr, c + dc]
    ]


def trace(skel: np.ndarray) -> tuple[list[np.ndarray], list[tuple[int, int, list]]]:
    """Nodes (mean pixel of each cluster of end or junction pixels) and
    edges (node a, node b, pixel chain from a to b)."""
    pix = list(zip(*np.nonzero(skel), strict=True))
    deg = {p: len(_neighbours(skel, *p)) for p in pix}
    special = {p for p in pix if deg[p] != 2}
    cluster: dict[tuple[int, int], int] = {}
    nodes: list[np.ndarray] = []
    for p in special:
        if p in cluster:
            continue
        stack, members = [p], []
        cluster[p] = len(nodes)
        while stack:
            q = stack.pop()
            members.append(q)
            for n in _neighbours(skel, *q):
                if n in special and n not in cluster:
                    cluster[n] = len(nodes)
                    stack.append(n)
        nodes.append(np.mean(members, axis=0))
    edges: list[tuple[int, int, list]] = []
    seen: set[tuple[int, int]] = set()
    for p in special:
        for n in _neighbours(skel, *p):
            if n in special or n in seen:
                continue
            chain, prev, cur = [p], p, n
            while cur not in special:
                seen.add(cur)
                chain.append(cur)
                nxt = [x for x in _neighbours(skel, *cur) if x != prev]
                nxt = [x for x in nxt if x not in seen or x in special]
                if not nxt:
                    break
                # Prefer a 4-neighbour step, so a chain does not skip a node.
                nxt.sort(key=lambda x: abs(x[0] - cur[0]) + abs(x[1] - cur[1]))
                prev, cur = cur, nxt[0]
            if cur in special:
                chain.append(cur)
                edges.append((cluster[p], cluster[cur], chain))
    # Edges directly between two special pixels of different clusters.
    for p in special:
        for n in _neighbours(skel, *p):
            if n in special and cluster[n] > cluster[p]:
                edges.append((cluster[p], cluster[n], [p, n]))
    return nodes, edges


def _length(chain: list, cell: float) -> float:
    a = np.asarray(chain, float)
    return float(np.linalg.norm(np.diff(a, axis=0), axis=1).sum() * cell)


def prune(
    nodes: list[np.ndarray],
    edges: list[tuple[int, int, list]],
    min_m: float,
    cell: float,
) -> list[tuple[int, int, list]]:
    """Drop dead-end edges shorter than ``min_m``, repeatedly."""
    while True:
        deg: dict[int, int] = {}
        for a, b, _ in edges:
            deg[a] = deg.get(a, 0) + 1
            deg[b] = deg.get(b, 0) + 1
        keep = [
            e
            for e in edges
            if not (
                (deg[e[0]] == 1 or deg[e[1]] == 1)
                and not (deg[e[0]] == 1 and deg[e[1]] == 1)
                and _length(e[2], cell) < min_m
            )
        ]
        if len(keep) == len(edges):
            return keep
        edges = keep


# The floor graph.


@dataclass
class FloorGraph:
    floor: int
    y: float
    nodes: dict[str, dict] = field(default_factory=dict)  # id: {xz, kind}
    edges: list[dict] = field(default_factory=list)  # u, v, length, width, kind

    def add_node(self, xz, kind: m.NavNodeKind) -> str:
        nid = f"n{self.floor}_{len(self.nodes)}"
        self.nodes[nid] = {"xz": np.asarray(xz, float), "kind": kind}
        return nid

    def add_edge(self, u: str, v: str, width: float) -> None:
        length = float(np.linalg.norm(self.nodes[u]["xz"] - self.nodes[v]["xz"]))
        self.edges.append({"u": u, "v": v, "length": length, "width": width})


def floor_graph(grid: Grid, floor: int, y: float, cfg: NavGraphConfig) -> FloorGraph:
    from scipy import ndimage
    from skimage import measure, morphology

    skel = morphology.skeletonize(grid.mask)
    dist = ndimage.distance_transform_edt(grid.mask) * grid.cell
    pnodes, pedges = trace(skel)
    pedges = prune(pnodes, pedges, cfg.min_spur_m, grid.cell)
    used = sorted({a for a, _, _ in pedges} | {b for _, b, _ in pedges})
    g = FloorGraph(floor, y)
    deg: dict[int, int] = {}
    for a, b, _ in pedges:
        deg[a] = deg.get(a, 0) + 1
        deg[b] = deg.get(b, 0) + 1
    ids = {
        i: g.add_node(
            grid.to_xz(pnodes[i])[0],
            m.NavNodeKind.JUNCTION if deg[i] >= 3 else m.NavNodeKind.CORRIDOR,
        )
        for i in used
    }
    for a, b, chain in pedges:
        if a == b and len(chain) < 3:
            continue
        rc = np.asarray(chain, float)
        # The distance runs to the centre of the first outside cell: one cell
        # more than the width.
        edt = min(dist[int(r), int(c)] for r, c in chain)
        width = max(0.0, 2.0 * float(edt) - grid.cell)
        simple = measure.approximate_polygon(rc, cfg.simplify_m / grid.cell)
        xz = grid.to_xz(simple)
        xz[0], xz[-1] = g.nodes[ids[a]]["xz"], g.nodes[ids[b]]["xz"]
        prev = ids[a]
        for k in range(1, len(xz)):
            seg = xz[k] - xz[k - 1]
            n = max(1, math.ceil(np.linalg.norm(seg) / cfg.max_node_spacing_m))
            for j in range(1, n + 1):
                last = k == len(xz) - 1 and j == n
                nid = (
                    ids[b]
                    if last
                    else g.add_node(xz[k - 1] + seg * j / n, m.NavNodeKind.CORRIDOR)
                )
                g.add_edge(prev, nid, width)
                prev = nid
    return g


def join_pieces(g: FloorGraph, cfg: NavGraphConfig) -> int:
    """Join every piece cut off from the largest one by an edge between its
    closest node pair, when within ``join_gap_m``. Returns the edges added."""
    import networkx as nx

    added = 0
    while True:
        gr = nx.Graph()
        gr.add_nodes_from(g.nodes)
        gr.add_edges_from((e["u"], e["v"]) for e in g.edges)
        parts = sorted(nx.connected_components(gr), key=len, reverse=True)
        if len(parts) < 2:
            return added
        main = list(parts[0])
        mp = np.array([g.nodes[n]["xz"] for n in main])
        best = None
        for part in parts[1:]:
            for n in part:
                d = np.linalg.norm(mp - g.nodes[n]["xz"], axis=1)
                i = int(np.argmin(d))
                if best is None or d[i] < best[0]:
                    best = (float(d[i]), main[i], n)
        if best is None or best[0] > cfg.join_gap_m:
            return added
        width = min((e["width"] for e in g.edges), default=0.0)
        g.add_edge(best[1], best[2], width)
        added += 1


def attach(g: FloorGraph, xz, kind: m.NavNodeKind, cfg: NavGraphConfig) -> str | None:
    """A node of ``kind`` at ``xz``, joined to the nearest point of a walk
    edge (split there); None when no edge is within ``attach_max_m``."""
    p = np.asarray(xz, float)
    best = None
    for i, e in enumerate(g.edges):
        if e.get("kind", m.EdgeKind.WALK) != m.EdgeKind.WALK:
            continue
        a, b = g.nodes[e["u"]]["xz"], g.nodes[e["v"]]["xz"]
        ab = b - a
        t = float(np.clip((p - a) @ ab / max(ab @ ab, 1e-12), 0.0, 1.0))
        d = float(np.linalg.norm(a + t * ab - p))
        if best is None or d < best[0]:
            best = (d, i, t)
    if best is None or best[0] > cfg.attach_max_m:
        return None
    _, i, t = best
    e = g.edges[i]
    a, b = g.nodes[e["u"]]["xz"], g.nodes[e["v"]]["xz"]
    if t <= 1e-6:
        foot = e["u"]
    elif t >= 1 - 1e-6:
        foot = e["v"]
    else:
        foot = g.add_node(a + t * (b - a), m.NavNodeKind.CORRIDOR)
        g.edges.pop(i)
        g.add_edge(e["u"], foot, e["width"])
        g.add_edge(foot, e["v"], e["width"])
    nid = g.add_node(p, kind)
    g.add_edge(foot, nid, g.edges[-1]["width"] if g.edges else 0.0)
    return nid


def lift_links(nodes: list[m.NavNode], cfg: NavGraphConfig) -> list[tuple[str, str]]:
    """Lift edges (docs/08 §7): lift doors on different floors within
    ``lift_stack_radius_m`` horizontally belong to one shaft, and every pair of
    its doors on floors a multiple of ``lift_floor_step`` apart is joined,
    lower floor first."""
    lifts = [n for n in nodes if n.kind == m.NavNodeKind.LIFT]
    group = list(range(len(lifts)))

    def root(i: int) -> int:
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for i, j in itertools.combinations(range(len(lifts)), 2):
        a, b = lifts[i], lifts[j]
        if a.floor != b.floor and (
            math.hypot(b.xyz[0] - a.xyz[0], b.xyz[2] - a.xyz[2])
            <= cfg.lift_stack_radius_m
        ):
            group[root(i)] = root(j)
    out = []
    for i, j in itertools.combinations(range(len(lifts)), 2):
        a, b = lifts[i], lifts[j]
        if (
            a.floor != b.floor
            and (b.floor - a.floor) % cfg.lift_floor_step == 0
            and root(i) == root(j)
        ):
            out.append((a.id, b.id) if a.floor < b.floor else (b.id, a.id))
    return out


def to_schema(
    floors: list[FloorGraph],
    stairs: list[tuple[str, str, float]],
    building_id: str,
    map_version: str,
    cfg: NavGraphConfig,
    routing: RoutingConfig | None = None,
) -> m.NavGraph:
    """``stairs``: (node on the lower floor, node on the upper floor,
    length of the climb). Lift doors stacked across floors get lift edges."""
    routing = routing or RoutingConfig()
    nodes, edges = [], []
    floor_of = {}
    for g in floors:
        for nid, n in g.nodes.items():
            floor_of[nid] = g.floor
            x, z = n["xz"]
            nodes.append(
                m.NavNode(id=nid, floor=g.floor, xyz=[x, g.y, z], kind=n["kind"])
            )
        for e in g.edges:
            edges.append(
                m.NavEdge(
                    id=f"e{len(edges)}",
                    u=e["u"],
                    v=e["v"],
                    length_m=e["length"],
                    accessible=e["width"] >= cfg.min_accessible_width_m,
                    width_m=e["width"],
                    floor_change=0,
                    kind=m.EdgeKind.WALK,
                    L_mean=cfg.default_localizability,
                )
            )
    for u, v, length in stairs:
        edges.append(
            m.NavEdge(
                id=f"e{len(edges)}",
                u=u,
                v=v,
                length_m=length,
                accessible=False,
                width_m=0.0,
                floor_change=floor_of[v] - floor_of[u],
                kind=m.EdgeKind.STAIRS,
                L_mean=cfg.default_localizability,
            )
        )
    # A ride costs the wait and the travel, as walking metres (docs/08 §7);
    # nothing localizes inside the car.
    by_id = {n.id: n for n in nodes}
    for u, v in lift_links(nodes, cfg):
        rise = by_id[v].floor - by_id[u].floor
        ride_s = routing.lift_wait_s + routing.lift_s_per_floor * rise
        edges.append(
            m.NavEdge(
                id=f"e{len(edges)}",
                u=u,
                v=v,
                length_m=ride_s * routing.walk_speed_m_s,
                accessible=True,
                width_m=0.0,
                floor_change=rise,
                kind=m.EdgeKind.LIFT,
                L_mean=0.0,
            )
        )
    return m.NavGraph(
        schema_version=SCHEMA_VERSION,
        building_id=building_id,
        map_version=map_version,
        floors=sorted(g.floor for g in floors),
        nodes=nodes,
        edges=edges,
    )


# From a run.

TAP_KINDS = {
    "LIFT_DOOR": m.NavNodeKind.LIFT,
    "STAIRS_START": m.NavNodeKind.STAIRS,
    "STAIRS_END": m.NavNodeKind.STAIRS,
    "ENTRANCE": m.NavNodeKind.ENTRANCE,
    "POI": m.NavNodeKind.POI,
}


def plot(floors: list[FloorGraph], grids: dict[int, Grid], labels: dict) -> list:
    """(title, base64 PNG) per floor: mask, edges and labelled nodes."""
    import base64
    import io

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colours = {
        m.NavNodeKind.JUNCTION: "k",
        m.NavNodeKind.CORRIDOR: "0.6",
        m.NavNodeKind.DOOR: "tab:blue",
        m.NavNodeKind.LIFT: "tab:red",
        m.NavNodeKind.STAIRS: "tab:orange",
        m.NavNodeKind.POI: "tab:green",
        m.NavNodeKind.ENTRANCE: "tab:purple",
    }
    out = []
    for g in floors:
        grid = grids[g.floor]
        h, w = grid.mask.shape
        fig, ax = plt.subplots(figsize=(11, 11 * h / max(w, 1) + 0.5))
        ext = [
            grid.origin_x,
            grid.origin_x + w * grid.cell,
            grid.origin_z + h * grid.cell,
            grid.origin_z,
        ]
        ax.imshow(grid.mask, cmap="Greys", alpha=0.25, extent=ext)
        for e in g.edges:
            a, b = g.nodes[e["u"]]["xz"], g.nodes[e["v"]]["xz"]
            ax.plot([a[0], b[0]], [a[1], b[1]], "-", color="tab:blue", lw=1)
        for nid, n in g.nodes.items():
            x, z = n["xz"]
            if n["kind"] == m.NavNodeKind.CORRIDOR:
                continue
            ax.plot(x, z, "o", ms=4, color=colours[n["kind"]])
            if nid in labels:
                ax.annotate(labels[nid], (x, z), fontsize=6, xytext=(3, 3),
                            textcoords="offset points")  # fmt: skip
        ax.set_aspect("equal")
        ax.set_xlabel("x in M, m")
        ax.set_ylabel("z in M, m")
        ax.set_title(f"Floor {g.floor}")
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=110)
        plt.close(fig)
        out.append((f"Floor {g.floor}", base64.b64encode(buf.getvalue()).decode()))
    return out
