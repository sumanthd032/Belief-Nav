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

/** Quarter turns of the floor view, anticlockwise on screen. One turn puts
 * +z to the right and +x up, which is how the PJ block's wall plans are
 * drawn. */
export type Turn = 0 | 1 | 2 | 3;

/** Size of the turned raster. */
export function turnedSize(t: Turn, w: number, h: number): [number, number] {
  return t % 2 ? [h, w] : [w, h];
}

/** A raster pixel in the turned view. */
export function turnPoint(
  t: Turn,
  w: number,
  h: number,
  px: number,
  py: number,
): [number, number] {
  if (t === 1) return [py, w - px];
  if (t === 2) return [w - px, h - py];
  if (t === 3) return [h - py, px];
  return [px, py];
}

export function unturnPoint(
  t: Turn,
  w: number,
  h: number,
  vx: number,
  vy: number,
): [number, number] {
  if (t === 1) return [w - vy, vx];
  if (t === 2) return [w - vx, h - vy];
  if (t === 3) return [vy, h - vx];
  return [vx, vy];
}

/** The SVG matrix that draws the raster image turned like turnPoint. */
export function turnMatrix(t: Turn, w: number, h: number): string {
  if (t === 1) return `matrix(0 -1 1 0 0 ${w})`;
  if (t === 2) return `matrix(-1 0 0 -1 ${w} ${h})`;
  if (t === 3) return `matrix(0 1 -1 0 ${h} 0)`;
  return "";
}

/** A view box showing all of a w x h area inside a box of the given aspect
 * (width / height), with a margin. */
export function fitView(w: number, h: number, aspect: number, margin = 0.04) {
  const mw = w * (1 + 2 * margin);
  const mh = h * (1 + 2 * margin);
  const vw = Math.max(mw, mh * aspect);
  const vh = vw / aspect;
  return { x: (w - vw) / 2, y: (h - vh) / 2, w: vw, h: vh };
}
