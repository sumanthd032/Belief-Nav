import { describe, expect, it } from "vitest";
import { checkProblems, diffLines } from "./Publish";

describe("publish summary", () => {
  it("lists only the parts that change", () => {
    const empty = { added: [], removed: [], changed: [] };
    expect(
      diffLines({
        nav_graph: {
          nodes: empty,
          edges: { added: ["e1", "e2"], removed: [], changed: ["e3"] },
        },
        scene_graph: { places: { added: [], removed: ["s1"], changed: [] } },
        text_anchors: { anchors: empty },
      }),
    ).toEqual([
      "Navigation graph edges: 2 added, 1 changed",
      "Places: 1 removed",
    ]);
  });

  it("flags floors in pieces and missing stairs", () => {
    expect(
      checkProblems({
        floors: {
          "5": { nodes: 10, pieces: [10] },
          "6": { nodes: 9, pieces: [7, 2] },
        },
        stairs_edges: 0,
      }),
    ).toEqual([
      "Floor 6: the graph is in 2 pieces (7, 2 nodes)",
      "No stairs join the floors",
    ]);
  });
});
