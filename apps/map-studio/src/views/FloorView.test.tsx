import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { NavEdge, NavNode } from "../api/types";
import { FloorView } from "./FloorView";

const raster = {
  floor: 5,
  width_px: 200,
  height_px: 100,
  metres_per_px: 0.1,
  origin_x_m: 0,
  origin_z_m: 0,
  floor_y_m: 0,
};
const nodes: NavNode[] = [
  { id: "n0", floor: 5, xyz: [1, 0, 1], kind: "JUNCTION" },
  { id: "n1", floor: 5, xyz: [5, 0, 1], kind: "DOOR" },
];
const edges: NavEdge[] = [
  {
    id: "e0",
    u: "n0",
    v: "n1",
    length_m: 4,
    bidirectional: true,
    accessible: true,
    width_m: 1.5,
    floor_change: 0,
    kind: "WALK",
    L_mean: 0.5,
  },
];
const layers = { graph: true, anchors: true, places: true, cloud: false };

describe("floor view", () => {
  it("draws the graph and selects what is clicked", () => {
    const onSelect = vi.fn();
    const { container } = render(
      <FloorView
        raster={raster}
        imageUrl=""
        nodes={nodes}
        edges={edges}
        anchors={[]}
        places={[]}
        proposals={[]}
        layers={layers}
        selection={null}
        onSelect={onSelect}
      />,
    );
    expect(screen.getByRole("img", { name: "Floor 5 plan" })).toBeTruthy();
    const circles = container.querySelectorAll("circle");
    expect(circles).toHaveLength(2);
    expect(circles[1].getAttribute("cx")).toBe("50");
    fireEvent.pointerDown(circles[1], { clientX: 0, clientY: 0, pointerId: 1 });
    fireEvent.pointerUp(circles[1], { clientX: 0, clientY: 0, pointerId: 1 });
    expect(onSelect).toHaveBeenCalledWith({ kind: "node", id: "n1" });
    fireEvent.pointerUp(container.querySelector("line")!, { pointerId: 1 });
    expect(onSelect).toHaveBeenCalledWith({ kind: "edge", id: "e0" });
  });
  it("hides the graph layer", () => {
    const { container } = render(
      <FloorView
        raster={raster}
        imageUrl=""
        nodes={nodes}
        edges={edges}
        anchors={[]}
        places={[]}
        proposals={[]}
        layers={{ ...layers, graph: false }}
        selection={null}
        onSelect={() => {}}
      />,
    );
    expect(container.querySelectorAll("circle, line")).toHaveLength(0);
  });
});
