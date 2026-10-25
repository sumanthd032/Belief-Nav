import { describe, expect, it } from "vitest";
import type { NavNode, SceneGraph } from "../api/types";
import {
  addRoom,
  formatHours,
  parseHours,
  removePlace,
  rename,
  setAffordances,
  setHidden,
  splitAliases,
} from "./places";

const scene: SceneGraph = {
  schema_version: "1.1.0",
  building_id: "b",
  map_version: "v",
  nodes: [],
};
const door: NavNode = { id: "n5_7", floor: 5, xyz: [3, 0.3, 4], kind: "DOOR" };

describe("place edits", () => {
  it("sets what a place offers, trimmed", () => {
    const { graph, id } = addRoom(scene, door, "CR 503", [], "ada");
    const g = setAffordances(graph, id, [" free classroom ", "", "seating"]);
    expect(g.nodes[0].affordances).toEqual(["free classroom", "seating"]);
  });

  it("adds a room on a graph node", () => {
    const { graph, id } = addRoom(
      scene,
      door,
      " CR 503 ",
      ["Classroom 503", " "],
      "ada",
    );
    const r = graph.nodes[0];
    expect(id).toBe("s_room_n5_7_0");
    expect(r).toMatchObject({
      kind: "ROOM",
      label: "CR 503",
      nav_node: "n5_7",
      floor: 5,
      verified_by: "ada",
    });
    expect(r.aliases).toEqual(["Classroom 503"]);
    expect(addRoom(graph, door, "Second", [], "ada").id).toBe("s_room_n5_7_1");
  });
  it("renames, hides and removes", () => {
    let g = addRoom(scene, door, "CR 503", [], "ada").graph;
    const id = g.nodes[0].id;
    g = rename(g, id, "Tutorial room", splitAliases("TR 1, tutorial"));
    expect(g.nodes[0]).toMatchObject({
      label: "Tutorial room",
      aliases: ["TR 1", "tutorial"],
    });
    expect(rename(g, id, "  ", []).nodes[0].label).toBe("Tutorial room");
    g = setHidden(g, id, true);
    expect(g.nodes[0].knowledge?.access).toBe("RESTRICTED");
    expect(removePlace(g, id).nodes).toHaveLength(0);
  });
});

describe("opening hours", () => {
  it("reads day ranges and lists and writes them back", () => {
    const h = parseHours("Mon-Fri 9:00-17:30\nsat,Sun 10.00 - 13:00");
    expect(h).toEqual([
      { days: [1, 2, 3, 4, 5], open: "09:00", close: "17:30" },
      { days: [6, 7], open: "10:00", close: "13:00" },
    ]);
    expect(formatHours(h)).toBe("Mon-Fri 09:00-17:30\nSat,Sun 10:00-13:00");
    expect(parseHours(formatHours(h))).toEqual(h);
  });

  it("rejects bad lines with a message", () => {
    expect(() => parseHours("Funday 09:00-10:00")).toThrow(/not a day/);
    expect(() => parseHours("Mon 10:00-09:00")).toThrow(/closes before/);
    expect(() => parseHours("Mon 25:00-26:00")).toThrow(/not a time/);
  });
});
