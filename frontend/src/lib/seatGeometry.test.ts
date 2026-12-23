import { describe, expect, it } from "vitest";
import { rowLabelPoint, rowRadius, seatPoint } from "./seatGeometry";

describe("seatPoint", () => {
  it("puts the middle seat of an odd row straight above the centre line", () => {
    const p = seatPoint(2, 7, 3); // row C, seat 4 of 7
    expect(p.x).toBeCloseTo(320, 6);
    expect(p.y).toBeCloseTo(152, 6); // 712 - 560
    expect(p.angle).toBeCloseTo(0, 9);
  });
  it("places A1 of a 7-seat row at a known spot, rotated to face the ground", () => {
    const p = seatPoint(0, 7, 0);
    expect(p.angle).toBeCloseTo(-0.159375, 6); // -3 * 34 / 640
    expect(p.x).toBeCloseTo(218.4313, 3);
    expect(p.y).toBeCloseTo(71.8891, 3);
  });
  it("is symmetric: first and last seats mirror each other", () => {
    const a = seatPoint(1, 8, 0);
    const b = seatPoint(1, 8, 7);
    expect(a.x + b.x).toBeCloseTo(640, 6);
    expect(a.y).toBeCloseTo(b.y, 6);
  });
  it("uses each row's own length, not a fixed one", () => {
    // Row of 10 is wider than row of 7 at the same radius.
    expect(seatPoint(0, 10, 0).x).toBeLessThan(seatPoint(0, 7, 0).x);
  });
});

describe("rowRadius / rowLabelPoint", () => {
  it("grows 36 px per row", () => {
    expect(rowRadius(0)).toBe(640);
    expect(rowRadius(4)).toBe(784);
  });
  it("puts the row letter left of the first seat", () => {
    expect(rowLabelPoint(0, 7).x).toBeLessThan(seatPoint(0, 7, 0).x);
  });
});
