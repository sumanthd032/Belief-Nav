import { fireEvent, render, screen } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import type { NavEdge, NavNode, Proposal } from "../api/types";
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
const layers = {
  graph: true,
  anchors: true,
  places: true,
  proposals: false,
  cloud: false,
};
const proposal: Proposal = {
  id: "poi_f5_0",
  label: "fire extinguisher",
  floor: 5,
  xyz: [3, 1, 3],
  n_views: 3,
  score_max: 0.5,
  score_mean: 0.4,
  status: "proposed",
} as Proposal;

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    disconnect() {}
    unobserve() {}
  } as unknown as typeof ResizeObserver;
});

function view(over: Partial<Parameters<typeof FloorView>[0]> = {}) {
  return render(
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
      onSelect={() => {}}
      {...over}
    />,
  );
}

const click = (el: Element, x = 0, y = 0) => {
  fireEvent.pointerDown(el, {
    clientX: x,
    clientY: y,
    pointerId: 1,
    button: 0,
  });
  fireEvent.pointerUp(el, { clientX: x, clientY: y, pointerId: 1 });
};

describe("floor view", () => {
  it("draws the graph and selects what is clicked", () => {
    const onSelect = vi.fn();
    const { container } = view({ onSelect });
    expect(screen.getByRole("img", { name: "Floor 5 plan" })).toBeTruthy();
    const n1 = container.querySelector('[data-sel="node:n1"] circle')!;
    expect(n1.getAttribute("cx")).toBe("50");
    click(n1);
    expect(onSelect).toHaveBeenCalledWith({ kind: "node", id: "n1" });
    click(container.querySelector('[data-sel="edge:e0"] line')!);
    expect(onSelect).toHaveBeenCalledWith({ kind: "edge", id: "e0" });
  });

  it("does not move a node that is not selected", () => {
    const onNodeMoved = vi.fn();
    const onSelect = vi.fn();
    const { container } = view({ onNodeMoved, onSelect });
    const n1 = container.querySelector('[data-sel="node:n1"] circle')!;
    fireEvent.pointerDown(n1, {
      clientX: 0,
      clientY: 0,
      pointerId: 1,
      button: 0,
    });
    fireEvent.pointerMove(n1, { clientX: 30, clientY: 0, pointerId: 1 });
    fireEvent.pointerUp(n1, { clientX: 30, clientY: 0, pointerId: 1 });
    expect(onNodeMoved).not.toHaveBeenCalled();
    expect(onSelect).not.toHaveBeenCalled(); // a drag pans, it does not select
  });

  it("moves the selected node when dragged", () => {
    const onNodeMoved = vi.fn();
    const { container } = view({
      onNodeMoved,
      selection: { kind: "node", id: "n1" },
    });
    const n1 = container.querySelector('[data-sel="node:n1"] circle')!;
    fireEvent.pointerDown(n1, {
      clientX: 0,
      clientY: 0,
      pointerId: 1,
      button: 0,
    });
    fireEvent.pointerMove(n1, { clientX: 30, clientY: 0, pointerId: 1 });
    fireEvent.pointerUp(n1, { clientX: 30, clientY: 0, pointerId: 1 });
    expect(onNodeMoved).toHaveBeenCalledOnce();
    expect(onNodeMoved.mock.calls[0][0]).toBe("n1");
  });

  it("shows proposals only on request or when selected", () => {
    const one = { proposals: [proposal] };
    const sel = '[data-sel="proposal:poi_f5_0"]';
    expect(view(one).container.querySelector(sel)).toBeNull();
    expect(
      view({
        ...one,
        layers: { ...layers, proposals: true },
      }).container.querySelector(sel),
    ).not.toBeNull();
    expect(
      view({
        ...one,
        selection: { kind: "proposal", id: "poi_f5_0" },
      }).container.querySelector(sel),
    ).not.toBeNull();
  });

  it("hides the graph layer", () => {
    const { container } = view({ layers: { ...layers, graph: false } });
    expect(container.querySelectorAll("[data-sel]")).toHaveLength(0);
  });
});
