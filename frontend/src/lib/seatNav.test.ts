import { describe, expect, it } from "vitest";
import { nextSeatId, type NavRow } from "./seatNav";

// Row A (top, nearest the ground) has 3 seats, row B has 4, row C has 2.
const rows: NavRow[] = [
  { seats: [{ id: 1, x: 100 }, { id: 2, x: 200 }, { id: 3, x: 300 }] },
  { seats: [{ id: 4, x: 60 }, { id: 5, x: 160 }, { id: 6, x: 260 }, { id: 7, x: 360 }] },
  { seats: [{ id: 8, x: 180 }, { id: 9, x: 280 }] },
];

describe("nextSeatId", () => {
  it("ArrowRight / ArrowLeft move along the row and stop at the ends (no wrap)", () => {
    expect(nextSeatId(rows, 1, "ArrowRight")).toBe(2);
    expect(nextSeatId(rows, 3, "ArrowRight")).toBeNull();
    expect(nextSeatId(rows, 2, "ArrowLeft")).toBe(1);
    expect(nextSeatId(rows, 1, "ArrowLeft")).toBeNull();
  });

  it("ArrowDown goes to the nearest seat by x in the next row, ArrowUp in the previous row", () => {
    expect(nextSeatId(rows, 2, "ArrowDown")).toBe(5); // x 200 -> 160 (40) beats 260 (60)
    expect(nextSeatId(rows, 7, "ArrowDown")).toBe(9); // x 360 -> 280
    expect(nextSeatId(rows, 9, "ArrowUp")).toBe(6); // x 280 -> 260
    expect(nextSeatId(rows, 4, "ArrowUp")).toBe(1); // x 60 -> 100
  });

  it("does not move past the first or last row", () => {
    expect(nextSeatId(rows, 2, "ArrowUp")).toBeNull();
    expect(nextSeatId(rows, 8, "ArrowDown")).toBeNull();
  });

  it("Home and End jump to the ends of the row", () => {
    expect(nextSeatId(rows, 6, "Home")).toBe(4);
    expect(nextSeatId(rows, 5, "End")).toBe(7);
    expect(nextSeatId(rows, 4, "Home")).toBeNull();
  });

  it("an unknown seat id gives null", () => {
    expect(nextSeatId(rows, 99, "ArrowRight")).toBeNull();
  });

  it("a tie in distance picks the left seat (stable)", () => {
    const r: NavRow[] = [{ seats: [{ id: 1, x: 100 }] }, { seats: [{ id: 2, x: 80 }, { id: 3, x: 120 }] }];
    expect(nextSeatId(r, 1, "ArrowDown")).toBe(2);
  });
});
