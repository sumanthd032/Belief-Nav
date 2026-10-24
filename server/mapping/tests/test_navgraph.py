import networkx as nx
import numpy as np
import pytest

from beliefnav_core.config import NavGraphConfig, RoutingConfig
from beliefnav_core.schemas.maps import EdgeKind, NavNodeKind
from beliefnav_map import navgraph

CFG = NavGraphConfig()


def line(a, b, step=0.3):
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = int(np.linalg.norm(b - a) / step) + 1
    return np.linspace(a, b, n)


def floor_paths():
    """A 30 m by 20 m loop and a middle corridor across it."""
    loop = np.vstack(
        [line([0, 0], [30, 0]), line([30, 0], [30, 20]), line([30, 20], [0, 20]),
         line([0, 20], [0, 0])]
    )  # fmt: skip
    middle = line([15, 0], [15, 20])
    return [loop, middle]


@pytest.fixture(scope="module")
def graph():
    grid = navgraph.walkable(floor_paths(), CFG)
    return grid, navgraph.floor_graph(grid, 5, 0.0, CFG)


def as_nx(g):
    G = nx.Graph()
    for e in g.edges:
        G.add_edge(e["u"], e["v"], length=e["length"])
    return G


def test_mask_covers_the_paths_with_their_width(graph):
    grid, _ = graph
    rc = grid.to_cell(np.array([[15.0, 10.0], [15.0 + 0.6, 10.0]]))
    assert grid.mask[int(rc[0, 0]), int(rc[0, 1])]
    assert not grid.mask[int(rc[1, 0]), int(rc[1, 1])]


def test_graph_follows_the_corridors(graph):
    _, g = graph
    G = as_nx(g)
    assert nx.is_connected(G)
    total = sum(e["length"] for e in g.edges)
    assert total == pytest.approx(2 * (30 + 20) + 20, rel=0.05)
    junctions = [n for n, v in g.nodes.items() if v["kind"] == NavNodeKind.JUNCTION]
    assert len(junctions) >= 2
    assert all(e["length"] <= CFG.max_node_spacing_m + 1e-6 for e in g.edges)
    widths = [e["width"] for e in g.edges]
    assert np.median(widths) == pytest.approx(2 * CFG.path_dilation_m, abs=0.25)


def test_route_lengths_match_the_layout(graph):
    _, g = graph
    G = as_nx(g)

    def near(xz):
        return min(g.nodes, key=lambda n: np.linalg.norm(g.nodes[n]["xz"] - xz))

    d = nx.shortest_path_length(G, near([0, 0]), near([30, 20]), weight="length")
    assert d == pytest.approx(50.0, rel=0.05)


def test_attach_splits_the_nearest_edge():
    grid = navgraph.walkable(floor_paths(), CFG)
    g = navgraph.floor_graph(grid, 5, 0.0, CFG)
    n_edges = len(g.edges)
    nid = navgraph.attach(g, [7.3, 2.0], NavNodeKind.DOOR, CFG)
    assert nid is not None
    assert g.nodes[nid]["kind"] == NavNodeKind.DOOR
    assert len(g.edges) == n_edges + 2
    assert nx.is_connected(as_nx(g))
    assert navgraph.attach(g, [7.3, 10.0], NavNodeKind.DOOR, CFG) is None


def test_spurs_are_pruned():
    paths = [line([0, 0], [20, 0]), line([10, 0], [10, 0.5])]
    grid = navgraph.walkable(paths, CFG)
    g = navgraph.floor_graph(grid, 5, 0.0, CFG)
    xs = [n["xz"] for n in g.nodes.values()]
    assert max(abs(x[1]) for x in xs) < 0.3


def test_schema_with_stairs_between_floors(graph):
    grid, g5 = graph
    g6 = navgraph.floor_graph(grid, 6, 3.57, CFG)
    s5 = navgraph.attach(g5, [0.0, 10.0], NavNodeKind.STAIRS, CFG)
    s6 = navgraph.attach(g6, [0.0, 10.0], NavNodeKind.STAIRS, CFG)
    nav = navgraph.to_schema([g5, g6], [(s5, s6, 9.0)], "test", "draft", CFG)
    stairs = [e for e in nav.edges if e.kind == EdgeKind.STAIRS]
    assert len(stairs) == 1
    assert stairs[0].floor_change == 1
    assert not stairs[0].accessible
    assert nav.floors == [5, 6]


def test_stacked_lift_doors_get_lift_edges(graph):
    grid, g5 = graph
    g6 = navgraph.floor_graph(grid, 6, 3.57, CFG)
    g7 = navgraph.floor_graph(grid, 7, 7.14, CFG)
    l5 = navgraph.attach(g5, [20.0, 1.0], NavNodeKind.LIFT, CFG)
    l6 = navgraph.attach(g6, [20.5, 1.0], NavNodeKind.LIFT, CFG)
    l7 = navgraph.attach(g7, [20.0, 1.0], NavNodeKind.LIFT, CFG)
    # A lift door 10 m away on floor 6 is another shaft.
    navgraph.attach(g6, [10.0, 1.0], NavNodeKind.LIFT, CFG)
    nav = navgraph.to_schema([g5, g6, g7], [], "test", "draft", CFG)
    lifts = {(e.u, e.v): e for e in nav.edges if e.kind == EdgeKind.LIFT}
    assert set(lifts) == {(l5, l6), (l6, l7), (l5, l7)}
    r = RoutingConfig()
    e = lifts[(l5, l6)]
    assert e.floor_change == 1 and e.accessible
    assert e.length_m == (r.lift_wait_s + r.lift_s_per_floor) * r.walk_speed_m_s
    assert lifts[(l5, l7)].floor_change == 2


def test_odd_and_even_lifts_give_no_ride_between_neighbour_floors(graph):
    grid, _ = graph
    cfg = NavGraphConfig(lift_floor_step=2)
    g5 = navgraph.floor_graph(grid, 5, 0.0, cfg)
    g6 = navgraph.floor_graph(grid, 6, 3.57, cfg)
    g7 = navgraph.floor_graph(grid, 7, 7.14, cfg)
    l5 = navgraph.attach(g5, [20.0, 1.0], NavNodeKind.LIFT, cfg)
    navgraph.attach(g6, [20.5, 1.0], NavNodeKind.LIFT, cfg)
    l7 = navgraph.attach(g7, [20.0, 1.0], NavNodeKind.LIFT, cfg)
    nav = navgraph.to_schema([g5, g6, g7], [], "test", "draft", cfg)
    assert [(e.u, e.v) for e in nav.edges if e.kind == EdgeKind.LIFT] == [(l5, l7)]


def test_a_cut_off_piece_joins_the_main_graph_when_close():
    paths = [line([0, 0], [20, 0]), line([10, 1.6], [10, 6])]  # a landing 1.6 m off
    cfg = NavGraphConfig(path_dilation_m=0.3)
    grid = navgraph.walkable(paths, cfg)
    g = navgraph.floor_graph(grid, 5, 0.0, cfg)
    assert not nx.is_connected(as_nx(g))
    assert navgraph.join_pieces(g, cfg) == 1
    assert nx.is_connected(as_nx(g))
    far = navgraph.floor_graph(
        navgraph.walkable([line([0, 0], [20, 0]), line([10, 8], [10, 12])], cfg),
        5,
        0.0,
        cfg,
    )
    assert navgraph.join_pieces(far, cfg) == 0
