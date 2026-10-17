import { describe, expect, it } from "vitest";
import {
  fitView,
  toMetres,
  toPixel,
  turnedSize,
  turnPoint,
  unturnPoint,
  zoomAbout,
} from "./geometry";

const r = {
  floor: 5,
  width_px: 600,
  height_px: 700,
  metres_per_px: 0.1,
  origin_x_m: -15,
  origin_z_m: -40,
  floor_y_m: 0.3,
};

describe("floor raster geometry", () => {
  it("round-trips metres and pixels", () => {
    expect(toPixel(r, 0, 0)).toEqual([150, 400]);
    const [x, z] = toMetres(r, ...toPixel(r, 12.3, -7.5));
    expect(x).toBeCloseTo(12.3);
    expect(z).toBeCloseTo(-7.5);
  });
  it("zooms about a fixed point", () => {
    const v = zoomAbout({ x: 0, y: 0, w: 100, h: 50 }, 0.5, 50, 25);
    expect(v).toEqual({ x: 25, y: 12.5, w: 50, h: 25 });
  });
});

describe("turned views", () => {
  it("turns and unturns every corner", () => {
    for (const t of [0, 1, 2, 3] as const) {
      const [tw, th] = turnedSize(t, 600, 700);
      for (const [px, py] of [
        [0, 0],
        [600, 0],
        [0, 700],
        [120, 333],
      ] as const) {
        const [vx, vy] = turnPoint(t, 600, 700, px, py);
        expect(vx).toBeGreaterThanOrEqual(0);
        expect(vx).toBeLessThanOrEqual(tw);
        expect(vy).toBeLessThanOrEqual(th);
        expect(unturnPoint(t, 600, 700, vx, vy)).toEqual([px, py]);
      }
    }
  });

  it("puts +z to the right and +x up with one turn", () => {
    const [x0, y0] = turnPoint(1, 600, 700, 100, 100);
    const [xz, yz] = turnPoint(1, 600, 700, 100, 200); // +z
    const [xx, yx] = turnPoint(1, 600, 700, 200, 100); // +x
    expect(xz).toBeGreaterThan(x0);
    expect(yz).toBe(y0);
    expect(yx).toBeLessThan(y0);
    expect(xx).toBe(x0);
  });

  it("fits a tall area into a wide box", () => {
    const v = fitView(100, 200, 2, 0);
    expect(v.h).toBe(200);
    expect(v.w).toBe(400);
    expect(v.x).toBe(-150);
  });
});
