import type { Knowledge, NavNode, SceneGraph, SceneNode } from "../api/types";

/** Edits of the place graph (S8.5, S8.6). Each returns a new graph. */

const now = () => new Date().toISOString();

export function addRoom(
  g: SceneGraph,
  at: NavNode,
  label: string,
  aliases: string[],
  user: string,
): { graph: SceneGraph; id: string } {
  const taken = new Set(g.nodes.map((n) => n.id));
  let i = 0;
  while (taken.has(`s_room_${at.id}_${i}`)) i++;
  const id = `s_room_${at.id}_${i}`;
  const room: SceneNode = {
    id,
    kind: "ROOM",
    parent: `floor_${at.floor}`,
    floor: at.floor,
    xyz: at.xyz,
    nav_node: at.id,
    label: label.trim(),
    aliases: aliases.map((a) => a.trim()).filter(Boolean),
    verified: true,
    verified_by: user,
    updated_at: now(),
  };
  return { graph: { ...g, nodes: [...g.nodes, room] }, id };
}

function patch(
  g: SceneGraph,
  id: string,
  f: (n: SceneNode) => SceneNode,
): SceneGraph {
  return {
    ...g,
    nodes: g.nodes.map((n) =>
      n.id === id ? { ...f(n), updated_at: now() } : n,
    ),
  };
}

export function rename(
  g: SceneGraph,
  id: string,
  label: string,
  aliases: string[],
): SceneGraph {
  return patch(g, id, (n) => ({
    ...n,
    label: label.trim() || n.label,
    aliases: aliases.map((a) => a.trim()).filter(Boolean),
  }));
}

export function setKnowledge(
  g: SceneGraph,
  id: string,
  k: Partial<Knowledge>,
): SceneGraph {
  return patch(g, id, (n) => ({
    ...n,
    knowledge: { ...(n.knowledge ?? {}), ...k },
  }));
}

export function setHidden(
  g: SceneGraph,
  id: string,
  hidden: boolean,
): SceneGraph {
  return setKnowledge(g, id, { access: hidden ? "RESTRICTED" : "PUBLIC" });
}

export function removePlace(g: SceneGraph, id: string): SceneGraph {
  return { ...g, nodes: g.nodes.filter((n) => n.id !== id) };
}

export function splitAliases(text: string): string[] {
  return text
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}
