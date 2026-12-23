import { describe, expect, it } from "vitest";
import type { BlockOut } from "@/api/types";
import { MOCK_BLOCKS } from "@/api/mock/fixtures";
import { describeRun, dimReason, findBestAcrossBlocks, findBestRun } from "./bestView";
import { row, seat } from "./seat-fixtures";

describe("findBestRun", () => {
  it("finds the adjacent pair with the highest average", () => {
    const seats = row("A", [70, 80, 90, 60, 95, 96, 50]);
    const run = findBestRun(seats, 2);
    expect(run?.seatIds).toEqual([5, 6]); // 95 + 96
    expect(run?.avgScore).toBe(95.5);
    expect(run?.firstNumber).toBe(5);
  });
  it("never uses a seat that is held or sold, so the run cannot span it", () => {
    const seats = row("A", [90, 90, 90, 90]);
    seats[1].status = "booked";
    // Seats 3 and 4 are the only free adjacent pair.
    expect(findBestRun(seats, 2)?.seatIds).toEqual([3, 4]);
    expect(findBestRun(seats, 3)).toBeNull();
  });
  it("never suggests restricted seats", () => {
    const seats = row("A", [99, 99, 60, 60]);
    seats[0].restricted_view = true;
    // Seat 1 (99) is restricted, so the best pair is 2 + 3, not 1 + 2.
    expect(findBestRun(seats, 2)?.seatIds).toEqual([2, 3]);
  });
  it("does not join seats from different rows", () => {
    const seats = [...row("A", [90], 1), ...row("B", [90], 2)];
    expect(findBestRun(seats, 2)).toBeNull();
  });
  it("respects the all-in budget per ticket", () => {
    const seats = row("A", [90, 90], 1, { price_paise: 100000, fee_paise: 10000 });
    expect(findBestRun(seats, 2, 109999)).toBeNull();
    expect(findBestRun(seats, 2, 110000)).not.toBeNull();
  });
  it("returns the earlier row on an equal average", () => {
    const seats = [...row("B", [80, 80], 10), ...row("A", [80, 80], 1)];
    expect(findBestRun(seats, 2)?.row).toBe("A");
  });
  it("works for one seat", () => {
    expect(findBestRun(row("A", [10, 77, 20]), 1)?.seatIds).toEqual([2]);
  });
});

describe("findBestAcrossBlocks and dimReason", () => {
  const seats = [
    ...row("A", [70, 70, 70], 1, { block_code: "N.L" }),
    ...row("A", [90, 92, 91], 10, { block_code: "N.U" }),
  ];
  const blocks: BlockOut[] = MOCK_BLOCKS.filter((b) => ["N.L", "N.U"].includes(b.block_code));
  it("picks the block holding the best run", () => {
    const run = findBestAcrossBlocks(seats, blocks, 2, null);
    expect(run?.blockCode).toBe("N.U");
    expect(run?.seatIds).toEqual([11, 12]);
  });
  it("skips blocks over budget", () => {
    // N.U all-in is 4500 + 450 = 4950 rupees; N.L is 7645.
    const run = findBestAcrossBlocks(seats, blocks, 2, 400000);
    expect(run).toBeNull();
  });
  it("explains why a block is dimmed", () => {
    const [nl, nu] = blocks;
    expect(dimReason({ ...nl, seats_left: 0 }, seats, 2, null)).toBe("sold_out");
    expect(dimReason(nl, seats, 2, 100000)).toBe("over_budget");
    expect(dimReason(nl, seats, 4, null)).toBe("no_n_together");
    expect(dimReason(nu, seats, 2, null)).toBeNull();
  });
  it("does not dim for N-together before the seat map has loaded", () => {
    expect(dimReason(blocks[0], undefined, 6, null)).toBeNull();
  });
});

describe("describeRun", () => {
  it("writes the toast text from the spec", () => {
    const run = findBestRun(row("E", [96, 96]), 2, null)!;
    expect(describeRun({ ...run, row: "E", firstNumber: 7, lastNumber: 8 }, "North Pavilion", "Lower")).toBe(
      "North Pavilion · Lower, E7–8 · view 96/100",
    );
  });
  it("keeps a single seat simple", () => {
    const run = findBestRun([seat({ row_label: "C", seat_number: 4, view_score: 88 })], 1, null)!;
    expect(describeRun(run, "South", "Upper")).toBe("South · Upper, C4 · view 88/100");
  });
});
