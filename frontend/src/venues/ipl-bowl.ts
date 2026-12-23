// Geometry for layout_key "ipl-bowl", from the prototype (Match.dc.html).
// Blocks are keyed by block_code: "<stand>.<L|U>", e.g. "NE.U".
// Prices, seats left and view scores come from the API, never from here.
export interface Stand {
  short: string; // label shown on the upper level
  angle: number; // degrees; the centre of the stand
  straight: boolean; // straight behind the bowler's arm
}

export interface VenueLayout {
  halfWidth: number; // degrees either side of the stand centre
  centre: { x: number; y: number };
  // [inner rx, inner ry, outer rx, outer ry]
  levels: Record<"L" | "U", [number, number, number, number]>;
  stands: Record<string, Stand>;
  floodlightAngles: number[];
}

const IPL_BOWL: VenueLayout = {
  halfWidth: 27,
  centre: { x: 360, y: 260 },
  levels: { L: [205, 148, 258, 186], U: [266, 192, 330, 238] },
  stands: {
    N: { short: "PAVILION", angle: -90, straight: true },
    NE: { short: "NORTH-EAST", angle: -30, straight: false },
    SE: { short: "SOUTH-EAST", angle: 30, straight: false },
    S: { short: "SOUTH", angle: 90, straight: true },
    SW: { short: "SOUTH-WEST", angle: 150, straight: false },
    NW: { short: "NORTH-WEST", angle: 210, straight: false },
  },
  floodlightAngles: [-140, -40, 40, 140],
};

const LAYOUTS: Record<string, VenueLayout> = { "ipl-bowl": IPL_BOWL };

export function getVenueLayout(key: string | null | undefined): VenueLayout | null {
  return key ? (LAYOUTS[key] ?? null) : null;
}

export interface BlockShape {
  d: string; // ring segment
  rowsD: string; // three thin row arcs
  tx: string;
  ty: string;
  label: string;
  straight: boolean;
}

export function blockShape(layout: VenueLayout, code: string): BlockShape | null {
  const [standCode, levelCode] = code.split(".");
  const stand = layout.stands[standCode];
  const level = levelCode === "L" || levelCode === "U" ? levelCode : null;
  if (!stand || !level) return null;

  const { x: cx, y: cy } = layout.centre;
  const pt = (rx: number, ry: number, deg: number) => {
    const r = (deg * Math.PI) / 180;
    return `${(cx + rx * Math.cos(r)).toFixed(1)} ${(cy + ry * Math.sin(r)).toFixed(1)}`;
  };
  const [ri, rj, ro, rp] = layout.levels[level];
  const c = stand.angle;
  const h = layout.halfWidth;

  const d =
    `M ${pt(ro, rp, c - h)} A ${ro} ${rp} 0 0 1 ${pt(ro, rp, c + h)} ` +
    `L ${pt(ri, rj, c + h)} A ${ri} ${rj} 0 0 0 ${pt(ri, rj, c - h)} Z`;

  let rowsD = "";
  for (let k = 1; k <= 3; k++) {
    const rx = ri + ((ro - ri) * k) / 4;
    const ry = rj + ((rp - rj) * k) / 4;
    rowsD += `M ${pt(rx, ry, c - h + 1.5)} A ${rx} ${ry} 0 0 1 ${pt(rx, ry, c + h - 1.5)} `;
  }

  const r = (c * Math.PI) / 180;
  const mid = (ri + ro) / 2;
  const midY = (rj + rp) / 2;
  return {
    d,
    rowsD: rowsD.trim(),
    tx: (cx + mid * Math.cos(r)).toFixed(1),
    ty: (cy + midY * Math.sin(r)).toFixed(1),
    label: level === "U" ? stand.short : stand.straight ? "LOWER" : "",
    straight: stand.straight,
  };
}

export function floodlights(layout: VenueLayout): { x: string; y: string }[] {
  return layout.floodlightAngles.map((a) => {
    const r = (a * Math.PI) / 180;
    return {
      x: (layout.centre.x + 356 * Math.cos(r)).toFixed(0),
      y: (layout.centre.y + 258 * Math.sin(r)).toFixed(0),
    };
  });
}

// Mowing stripes on the grass, as x positions.
export const STRIPES: number[] = Array.from({ length: 14 }, (_, i) => 165 + i * 30);
