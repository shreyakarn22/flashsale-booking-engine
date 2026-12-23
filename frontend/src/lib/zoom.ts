// Seat layout zoom (small screens). 1 = the spec's 640 x 392 layout.
export const ZOOM_MIN = 0.6;
export const ZOOM_MAX = 1.8;
export const ZOOM_STEP = 0.2;
/** Default on a phone: seats about 36 px wide, so a finger can hit one. */
export const ZOOM_PHONE_DEFAULT = 1.4;

export const clampZoom = (z: number): number => Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, z));

/** One button press up (+1) or down (-1); rounded so 1.2 + 0.2 is 1.4, not 1.4000000000000001. */
export function stepZoom(zoom: number, dir: 1 | -1): number {
  return clampZoom(Math.round((zoom + dir * ZOOM_STEP) * 10) / 10);
}

/** Two fingers moved from `startDist` apart to `dist` apart. */
export function pinchZoom(startZoom: number, startDist: number, dist: number): number {
  if (startDist <= 0) return startZoom;
  return clampZoom(startZoom * (dist / startDist));
}
