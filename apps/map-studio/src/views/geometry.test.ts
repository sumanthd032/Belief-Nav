import { describe, expect, it } from "vitest";
import { toMetres, toPixel, zoomAbout } from "./geometry";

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
