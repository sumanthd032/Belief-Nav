import type { FloorRaster } from "../api/types";

/** Map metres (x, z in M) to raster pixels: columns along +x, rows along
 * +z, from the top-left corner of the raster (FloorRaster). */
export function toPixel(
  r: FloorRaster,
  x: number,
  z: number,
): [number, number] {
  return [
    (x - r.origin_x_m) / r.metres_per_px,
    (z - r.origin_z_m) / r.metres_per_px,
  ];
}

export function toMetres(
  r: FloorRaster,
  px: number,
  py: number,
): [number, number] {
  return [
    r.origin_x_m + px * r.metres_per_px,
    r.origin_z_m + py * r.metres_per_px,
  ];
}

export interface ViewBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Zoom by ``factor`` about a point (in view-box units), clamped. */
export function zoomAbout(
  v: ViewBox,
  factor: number,
  cx: number,
  cy: number,
  min = 20,
): ViewBox {
  const w = Math.max(min, v.w * factor);
  const h = (v.h * w) / v.w;
  return {
    x: cx - ((cx - v.x) * w) / v.w,
    y: cy - ((cy - v.y) * h) / v.h,
    w,
    h,
  };
}
