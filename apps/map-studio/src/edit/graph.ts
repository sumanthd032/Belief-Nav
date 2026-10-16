import type {
  EdgeKind,
  NavEdge,
  NavGraph,
  NavNode,
  NavNodeKind,
  SceneGraph,
} from "../api/types";

/** Edits of the navigation graph (S8.4). Each returns a new graph; edge
 * lengths follow the nodes. Locked doors are not a graph state: a room's
 * hours or restricted access say when a door is closed (D-0134). */

const dist = (a: NavNode, b: NavNode) =>
  Math.hypot(a.xyz[0] - b.xyz[0], a.xyz[1] - b.xyz[1], a.xyz[2] - b.xyz[2]);

function freshId(prefix: string, taken: Set<string>): string {
  let i = 0;
  while (taken.has(`${prefix}${i}`)) i++;
  return `${prefix}${i}`;
}

export function addNode(
  g: NavGraph,
  floor: number,
  x: number,
  z: number,
  y: number,
  kind: NavNodeKind = "CORRIDOR",
): { graph: NavGraph; id: string } {
  const id = freshId(`n${floor}_s`, new Set(g.nodes.map((n) => n.id)));
  return {
    graph: { ...g, nodes: [...g.nodes, { id, floor, xyz: [x, y, z], kind }] },
    id,
  };
}

export function connect(
  g: NavGraph,
  u: string,
  v: string,
  width_m = 1.5,
): NavGraph {
  if (u === v) return g;
  if (g.edges.some((e) => (e.u === u && e.v === v) || (e.u === v && e.v === u)))
    return g;
  const a = g.nodes.find((n) => n.id === u);
  const b = g.nodes.find((n) => n.id === v);
  if (!a || !b) return g;
  const id = freshId("e_s", new Set(g.edges.map((e) => e.id)));
  const edge: NavEdge = {
    id,
    u,
    v,
    length_m: dist(a, b),
    bidirectional: true,
    accessible: true,
    width_m,
    floor_change: b.floor - a.floor,
    kind: a.floor === b.floor ? "WALK" : "STAIRS",
    L_mean: 0.5,
  };
  return { ...g, edges: [...g.edges, edge] };
}

export function moveNode(
  g: NavGraph,
  id: string,
  x: number,
  z: number,
): NavGraph {
  const nodes = g.nodes.map((n) =>
    n.id === id ? { ...n, xyz: [x, n.xyz[1], z] as NavNode["xyz"] } : n,
  );
  const at = new Map(nodes.map((n) => [n.id, n]));
  const edges = g.edges.map((e) =>
    e.u === id || e.v === id
      ? { ...e, length_m: dist(at.get(e.u)!, at.get(e.v)!) }
      : e,
  );
  return { ...g, nodes, edges };
}

/** Places that sit on a node; such a node cannot be deleted. */
export function placesOn(scene: SceneGraph, nodeId: string): string[] {
  return scene.nodes.filter((s) => s.nav_node === nodeId).map((s) => s.label);
}

export function deleteNode(g: NavGraph, id: string): NavGraph {
  return {
    ...g,
    nodes: g.nodes.filter((n) => n.id !== id),
    edges: g.edges.filter((e) => e.u !== id && e.v !== id),
  };
}

export function deleteEdge(g: NavGraph, id: string): NavGraph {
  return { ...g, edges: g.edges.filter((e) => e.id !== id) };
}

export function setNodeKind(
  g: NavGraph,
  id: string,
  kind: NavNodeKind,
): NavGraph {
  return {
    ...g,
    nodes: g.nodes.map((n) => (n.id === id ? { ...n, kind } : n)),
  };
}

export interface EdgePatch {
  kind?: EdgeKind;
  accessible?: boolean;
  bidirectional?: boolean;
  width_m?: number;
}

export function setEdge(g: NavGraph, id: string, patch: EdgePatch): NavGraph {
  return {
    ...g,
    edges: g.edges.map((e) => (e.id === id ? { ...e, ...patch } : e)),
  };
}

/** Reverse a one-way edge's direction. */
export function reverseEdge(g: NavGraph, id: string): NavGraph {
  return {
    ...g,
    edges: g.edges.map((e) =>
      e.id === id ? { ...e, u: e.v, v: e.u, floor_change: -e.floor_change } : e,
    ),
  };
}
