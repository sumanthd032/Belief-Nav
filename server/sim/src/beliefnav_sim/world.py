"""The simulated world: a synthetic building plus the truth the phone never
sees (access point positions), with the lookups the simulator needs."""

from __future__ import annotations

import heapq
import math
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cache

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import ActiveConfig
from beliefnav_core.schemas import maps as m
from beliefnav_sim import pj_building as pj
from beliefnav_sim.bundle import Building


@dataclass
class World:
    building: Building
    aps: list[pj.AccessPoint] = field(default_factory=list)

    def __post_init__(self) -> None:
        b = self.building
        self.spec = b.spec
        self.nodes = {n.id: n for n in b.nav.nodes}
        self.adj: dict[str, list[tuple[str, m.NavEdge]]] = defaultdict(list)
        for e in b.nav.edges:
            self.adj[e.u].append((e.v, e))
            if e.bidirectional:
                self.adj[e.v].append((e.u, e))
        self.floor_y = {f: pj.floor_y(self.spec, f) for f in self.spec.floors}
        self.place_nodes = [
            n
            for n in b.nav.nodes
            if n.kind in (m.NavNodeKind.CORRIDOR, m.NavNodeKind.JUNCTION)
        ]
        self._place_xyz = np.array([n.xyz for n in self.place_nodes])
        self._place_floor = np.array([n.floor for n in self.place_nodes])
        self.bins = ActiveConfig().heading_bins
        self.signature = {(s.node, s.bin): s for s in b.signatures.signatures}
        self.anchors = b.anchors.anchors
        self.rooms = [n for n in b.scene.nodes if n.kind is m.SceneKind.ROOM]

    @classmethod
    def pj(cls, case: str = "worst") -> World:
        return _pj_world(case)

    @property
    def floors(self) -> tuple[int, ...]:
        return tuple(self.spec.floors)

    def floor_of_height(self, y_floor: float) -> int:
        """The floor whose walking surface is nearest to height ``y_floor``."""
        return min(self.floors, key=lambda f: abs(self.floor_y[f] - y_floor))

    def nearest_place(self, xyz: np.ndarray, floor: int) -> m.NavNode:
        mask = self._place_floor == floor
        d = np.linalg.norm(
            self._place_xyz[mask][:, [0, 2]] - np.asarray(xyz)[[0, 2]], axis=1
        )
        return [n for n, keep in zip(self.place_nodes, mask, strict=True) if keep][
            int(np.argmin(d))
        ]

    def view(self, xyz: np.ndarray, floor: int, heading: float):
        """The view signature nearest to a camera position and view heading."""
        node = self.nearest_place(xyz, floor)
        return self.signature[(node.id, fr.heading_bin(heading, self.bins))]

    def route(
        self, start: str, goal: str, rng: np.random.Generator, step_free: bool = False
    ) -> list[str]:
        """Shortest path by length, with a little random jitter per edge so
        repeated sessions do not always take the same staircase."""
        jitter = {e.id: rng.uniform(1.0, 1.3) for e in self.building.nav.edges}
        dist = {start: 0.0}
        prev: dict[str, str] = {}
        heap = [(0.0, start)]
        while heap:
            d, u = heapq.heappop(heap)
            if u == goal:
                break
            if d > dist.get(u, math.inf):
                continue
            for v, e in self.adj[u]:
                if step_free and not e.accessible:
                    continue
                nd = d + e.length_m * jitter[e.id]
                if nd < dist.get(v, math.inf):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(heap, (nd, v))
        if goal not in dist:
            raise ValueError(f"no route from {start} to {goal}")
        path = [goal]
        while path[-1] != start:
            path.append(prev[path[-1]])
        return path[::-1]

    def edge(self, u: str, v: str) -> m.NavEdge:
        for w, e in self.adj[u]:
            if w == v:
                return e
        raise KeyError(f"no edge {u} to {v}")


@cache
def _pj_world(case: str) -> World:
    spec = pj.CASES[case]
    return World(pj.build(spec), pj.access_points(spec))
