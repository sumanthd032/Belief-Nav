import type {
  Knowledge,
  NavNode,
  OpeningHours,
  SceneGraph,
  SceneNode,
} from "../api/types";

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

/** What the place offers visitors, the words the need service reads. */
export function setAffordances(
  g: SceneGraph,
  id: string,
  affordances: string[],
): SceneGraph {
  return patch(g, id, (n) => ({
    ...n,
    affordances: affordances.map((a) => a.trim()).filter(Boolean),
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

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function dayList(days: number[]): string {
  const s = [...days].sort((a, b) => a - b);
  const parts: string[] = [];
  for (let i = 0; i < s.length;) {
    let j = i;
    while (j + 1 < s.length && s[j + 1] === s[j] + 1) j++;
    parts.push(
      j > i + 1
        ? `${DAY_NAMES[s[i] - 1]}-${DAY_NAMES[s[j] - 1]}`
        : s
            .slice(i, j + 1)
            .map((d) => DAY_NAMES[d - 1])
            .join(","),
    );
    i = j + 1;
  }
  return parts.join(",");
}

/** Opening hours as one line per rule, "Mon-Fri 09:00-17:00". */
export function formatHours(hours: OpeningHours[] | null | undefined): string {
  return (hours ?? [])
    .map((h) => `${dayList(h.days)} ${h.open}-${h.close}`)
    .join("\n");
}

function day(text: string): number {
  const i = DAY_NAMES.findIndex(
    (d) => d.toLowerCase() === text.trim().slice(0, 3).toLowerCase(),
  );
  if (i < 0) throw new Error(`"${text}" is not a day`);
  return i + 1;
}

function hhmm(text: string): string {
  const m = /^(\d{1,2})[:.](\d{2})$/.exec(text.trim());
  if (!m || Number(m[1]) > 23 || Number(m[2]) > 59)
    throw new Error(`"${text}" is not a time like 09:00`);
  return `${m[1].padStart(2, "0")}:${m[2]}`;
}

/** The inverse of formatHours. Throws with a readable message on a bad line. */
export function parseHours(text: string): OpeningHours[] {
  const out: OpeningHours[] = [];
  for (const line of text.split("\n").map((l) => l.trim())) {
    if (!line) continue;
    const m = /^(\S+)\s+(\S+)\s*-\s*(\S+)$/.exec(line);
    if (!m) throw new Error(`"${line}" should look like Mon-Fri 09:00-17:00`);
    const days = new Set<number>();
    for (const part of m[1].split(",")) {
      const [a, b] = part.split("-");
      const lo = day(a);
      const hi = b ? day(b) : lo;
      if (hi < lo) throw new Error(`"${part}" runs backwards`);
      for (let d = lo; d <= hi; d++) days.add(d);
    }
    const open = hhmm(m[2]);
    const close = hhmm(m[3]);
    if (close <= open) throw new Error(`"${line}" closes before it opens`);
    out.push({ days: [...days].sort((x, y) => x - y), open, close });
  }
  return out;
}
