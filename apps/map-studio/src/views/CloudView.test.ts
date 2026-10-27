import { describe, expect, it } from "vitest";
import type { NavNode } from "../api/types";
import {
  cutAbove,
  floorLevel,
  robustSphere,
  vertexColours,
  VIEW,
} from "./cloudScene";

const node = (y: number): NavNode => ({
  id: `n${y}`,
  floor: 5,
  xyz: [0, y, 0],
  kind: "CORRIDOR",
});

describe("3D view framing", () => {
  it("ignores a few far points", () => {
    const pts: number[] = [];
    for (let i = 0; i < 100; i++) pts.push(i % 10, 1, Math.floor(i / 10));
    pts.push(240, 1, 0); // one stray point 240 m away
    const s = robustSphere(new Float32Array(pts));
    expect(s.center.x).toBeCloseTo(5, 0);
    expect(s.radius).toBeLessThan(10);
  });
});

describe("3D view ceiling cut", () => {
  it("takes the floor from the graph nodes, else from the low points", () => {
    const xyz = new Float32Array([0, 10, 0, 0, 13, 0, 0, 12.9, 0]);
    expect(floorLevel(xyz, [node(17.8), node(18), node(18.2)])).toBe(18);
    expect(floorLevel(xyz, [])).toBe(10);
  });

  it("keeps the points and colours up to the cut", () => {
    const xyz = new Float32Array([1, 0.5, 2, 3, 2.5, 4, 5, 1.9, 6]);
    const rgb = new Uint8Array([10, 11, 12, 20, 21, 22, 30, 31, 32]);
    const kept = cutAbove(xyz, rgb, 2);
    expect(Array.from(kept.xyz)).toEqual([1, 0.5, 2, 5, 1.899999976158142, 6]);
    expect(Array.from(kept.rgb)).toEqual([10, 11, 12, 30, 31, 32]);
  });
});

describe("3D view colours", () => {
  it("turns photo colours into linear light", () => {
    const c = vertexColours(
      new Float32Array(3),
      new Uint8Array([0, 128, 255]),
      "photo",
      0,
    );
    expect(c[0]).toBe(0);
    expect(c[1]).toBeCloseTo(0.2158, 3);
    expect(c[2]).toBe(1);
  });

  it("ramps the height colour from the floor and clamps it", () => {
    const xyz = new Float32Array([0, 0, 0, 0, VIEW.heightSpanM * 4, 0]);
    const c = vertexColours(xyz, new Uint8Array(6), "height", 0);
    expect(Array.from(c.slice(0, 3))).not.toEqual(Array.from(c.slice(3, 6)));
    const top = vertexColours(
      new Float32Array([0, VIEW.heightSpanM, 0]),
      new Uint8Array(3),
      "height",
      0,
    );
    expect(Array.from(c.slice(3, 6))).toEqual(Array.from(top));
  });
});
