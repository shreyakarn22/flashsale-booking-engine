import { describe, expect, it } from "vitest";
import { blockShape, floodlights, getVenueLayout } from "./ipl-bowl";
import { MOCK_BLOCKS } from "@/api/mock/fixtures";

describe("getVenueLayout", () => {
  it("returns the layout for ipl-bowl", () => {
    expect(getVenueLayout("ipl-bowl")).not.toBeNull();
  });
  it("returns null for an unknown layout key", () => {
    expect(getVenueLayout("nope")).toBeNull();
    expect(getVenueLayout(null)).toBeNull();
    expect(getVenueLayout(undefined)).toBeNull();
  });
});

const L = getVenueLayout("ipl-bowl")!;

describe("blockShape", () => {
  it("has a shape for every seeded block code", () => {
    for (const b of MOCK_BLOCKS) {
      expect(blockShape(L, b.block_code), b.block_code).not.toBeNull();
    }
  });
  it("builds the ring-segment path for North Pavilion lower", () => {
    // stand at -90 deg, half-width 27 deg, lower level 205x148 -> 258x186
    expect(blockShape(L, "N.L")!.d).toBe(
      "M 242.9 94.3 A 258 186 0 0 1 477.1 94.3 L 453.1 128.1 A 205 148 0 0 0 266.9 128.1 Z",
    );
  });
  it("puts the label at the middle of the ring segment", () => {
    const s = blockShape(L, "N.L")!;
    expect([s.tx, s.ty]).toEqual(["360.0", "93.0"]);
  });
  it("draws three row arcs", () => {
    expect(blockShape(L, "N.L")!.rowsD.match(/M /g)).toHaveLength(3);
  });
  it("labels the upper level with the stand name, and only straight stands' lower level", () => {
    expect(blockShape(L, "N.U")!.label).toBe("PAVILION");
    expect(blockShape(L, "N.L")!.label).toBe("LOWER");
    expect(blockShape(L, "NE.L")!.label).toBe("");
    expect(blockShape(L, "NE.U")!.label).toBe("NORTH-EAST");
  });
  it("knows which stands are straight behind the bowler's arm", () => {
    expect(blockShape(L, "S.L")!.straight).toBe(true);
    expect(blockShape(L, "SE.L")!.straight).toBe(false);
  });
  it("returns null for an unknown code", () => {
    expect(blockShape(L, "ZZ.L")).toBeNull();
    expect(blockShape(L, "N.X")).toBeNull();
  });
});

describe("floodlights", () => {
  it("places four lights outside the bowl at -140, -40, 40 and 140 degrees", () => {
    // x = 360 + 356 cos a, y = 260 + 258 sin a, rounded to whole numbers
    expect(floodlights(L)).toEqual([
      { x: "87", y: "94" },
      { x: "633", y: "94" },
      { x: "633", y: "426" },
      { x: "87", y: "426" },
    ]);
  });
});
