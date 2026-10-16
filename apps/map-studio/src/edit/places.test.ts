import { describe, expect, it } from "vitest";
import type { NavNode, SceneGraph } from "../api/types";
import {
  addRoom,
  removePlace,
  rename,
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
