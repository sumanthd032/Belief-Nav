import { describe, expect, it } from "vitest";
import { robustSphere } from "./CloudView";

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
