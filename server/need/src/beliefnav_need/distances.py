"""Walking costs on the nav graph for the need planner (docs/06 §4 step 8).

The server needs costs between places, not turn-by-turn routes, so it uses
plain shortest paths: edge length plus ``floor_change_weight_m`` per floor
changed, the same edge weights as the phone router without its turn terms
(the phone keeps the full line-graph A*, D-0023). Step-free requests drop
edges that are not accessible.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from beliefnav_core.config import RoutingConfig
from beliefnav_core.schemas import maps as m


class Distances:
    def __init__(
        self, nav: m.NavGraph, step_free: bool, cfg: RoutingConfig | None = None
    ):
        cfg = cfg or RoutingConfig()
        self.map_version = nav.map_version
        self.index = {n.id: i for i, n in enumerate(nav.nodes)}
        rows, cols, w = [], [], []
        for e in nav.edges:
            if step_free and not e.accessible:
                continue
            cost = e.length_m + cfg.floor_change_weight_m * abs(e.floor_change)
            u, v = self.index[e.u], self.index[e.v]
            rows.append(u)
            cols.append(v)
            w.append(cost)
            if e.bidirectional:
                rows.append(v)
                cols.append(u)
                w.append(cost)
        n = len(nav.nodes)
        graph = csr_matrix((w, (rows, cols)), shape=(n, n))
        self.all_pairs: NDArray[np.float64] = dijkstra(graph, directed=True)

    def between(self, a: str, b: str) -> float:
        return float(self.all_pairs[self.index[a], self.index[b]])

    def matrix(self, sources: Sequence[str], targets: Sequence[str]) -> NDArray:
        s = [self.index[x] for x in sources]
        t = [self.index[x] for x in targets]
        return self.all_pairs[np.ix_(s, t)]

    def from_belief(
        self, starts: Sequence[tuple[str, float]], targets: Sequence[str]
    ) -> NDArray[np.float64]:
        """Belief-averaged cost ``sum_j w_j d(rho_j, c)`` (docs/07 §6.1)."""
        nodes = [s for s, _ in starts]
        w = np.array([x for _, x in starts], dtype=np.float64)
        w = w / w.sum()
        return w @ self.matrix(nodes, targets)

    def from_anywhere(self, targets: Sequence[str]) -> NDArray[np.float64]:
        """Mean cost to each target from the nodes that reach it: the start
        when the phone does not know where it is yet (D-0204)."""
        d = self.all_pairs[:, [self.index[x] for x in targets]]
        finite = np.isfinite(d)
        n = finite.sum(axis=0)
        total = np.where(finite, d, 0.0).sum(axis=0)
        return np.divide(total, n, out=np.full(len(targets), np.inf), where=n > 0)
