// Curved seat layout geometry (spec section 7). Row r (0 = nearest the
// ground) is an arc of radius 640 + 36r around a circle centre (320, -560).
export const ROW_LABELS = ["A", "B", "C", "D", "E"] as const;
export const SEAT_W = 26;
export const SEAT_H = 24;
export const LAYOUT_W = 640;
export const LAYOUT_H = 392;
const CENTRE_X = 320;
const CENTRE_Y = -560;
const ARC_STEP = 34; // arc length between seat centres, in px

export const rowRadius = (rowIndex: number): number => 640 + 36 * rowIndex;

export interface SeatPoint {
  x: number; // centre of the seat
  y: number;
  angle: number; // radians; rotate the seat by -angle so it faces the ground
}

/** Centre of seat `index` (0-based) in a row of `count` seats. No aisle. */
export function seatPoint(rowIndex: number, count: number, index: number): SeatPoint {
  const R = rowRadius(rowIndex);
  const phi = ((index - (count - 1) / 2) * ARC_STEP) / R;
  return {
    x: CENTRE_X + R * Math.sin(phi),
    y: R * Math.cos(phi) + CENTRE_Y,
    angle: phi,
  };
}

/** Where the row letter sits: just left of the first seat of the row. */
export function rowLabelPoint(rowIndex: number, count: number): { x: number; y: number } {
  const p = seatPoint(rowIndex, count, -1.2);
  return { x: p.x - 9, y: p.y - 8 };
}
