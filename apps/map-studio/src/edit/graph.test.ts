import { describe, expect, it } from "vitest";
import type { NavGraph, SceneGraph } from "../api/types";
import {
  addNode,
  connect,
  deleteNode,
  moveNode,
  placesOn,
  reverseEdge,
  setEdge,
} from "./graph";

const base: NavGraph = {
  schema_version: "1.1.0",
  building_id: "b",
  map_version: "v",
  floors: [5],
  nodes: [
    { id: "n5_0", floor: 5, xyz: [0, 0.3, 0], kind: "JUNCTION" },
    { id: "n5_1", floor: 5, xyz: [3, 0.3, 4], kind: "DOOR" },
  ],
  edges: [],
};

describe("graph edits", () => {
  it("adds, connects and measures", () => {
    let g = connect(base, "n5_0", "n5_1");
    expect(g.edges[0].length_m).toBeCloseTo(5);
    expect(connect(g, "n5_1", "n5_0").edges).toHaveLength(1); // no duplicate
    const added = addNode(g, 5, 6, 4, 0.3);
    expect(added.id).toBe("n5_s0");
    g = connect(added.graph, "n5_1", added.id);
    expect(g.edges[1].length_m).toBeCloseTo(3);
  });
  it("moving a node keeps edge lengths right", () => {
    const g = moveNode(connect(base, "n5_0", "n5_1"), "n5_1", 0, 2);
    expect(g.edges[0].length_m).toBeCloseTo(2);
  });
  it("deleting a node removes its edges", () => {
    const g = deleteNode(connect(base, "n5_0", "n5_1"), "n5_1");
    expect(g.nodes).toHaveLength(1);
    expect(g.edges).toHaveLength(0);
  });
  it("sets one-way and step-free and reverses", () => {
    let g = connect(base, "n5_0", "n5_1");
    const id = g.edges[0].id;
    g = setEdge(g, id, { bidirectional: false, accessible: false });
    expect(g.edges[0]).toMatchObject({
      bidirectional: false,
      accessible: false,
    });
    g = reverseEdge(g, id);
    expect([g.edges[0].u, g.edges[0].v]).toEqual(["n5_1", "n5_0"]);
  });
  it("finds places on a node", () => {
    const scene = {
      nodes: [
        {
          id: "s",
          kind: "ROOM",
          floor: 5,
          xyz: [0, 0, 0],
          nav_node: "n5_1",
          label: "CR 501",
          updated_at: "",
        },
      ],
    } as unknown as SceneGraph;
    expect(placesOn(scene, "n5_1")).toEqual(["CR 501"]);
  });
});
