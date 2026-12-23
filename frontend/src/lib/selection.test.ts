import { describe, expect, it } from "vitest";
import { lostSeats, nearestFreeSeat, seatLabel, toggleSeat } from "./selection";
import { row } from "./seat-fixtures";

describe("toggleSeat", () => {
  it("adds and removes", () => {
    expect(toggleSeat([], 1)).toEqual({ selected: [1], rejected: null });
    expect(toggleSeat([1, 2], 1)).toEqual({ selected: [2], rejected: null });
  });
  it("accepts exactly 6 and refuses the 7th", () => {
    let sel: number[] = [];
    for (let id = 1; id <= 6; id++) sel = toggleSeat(sel, id).selected;
    expect(sel).toHaveLength(6);
    const seventh = toggleSeat(sel, 7);
    expect(seventh.rejected).toBe("limit");
    expect(seventh.selected).toEqual(sel);
  });
  it("still lets you deselect when full", () => {
    expect(toggleSeat([1, 2, 3, 4, 5, 6], 3).selected).toHaveLength(5);
  });
});

describe("nearestFreeSeat", () => {
  it("suggests the neighbour, preferring the higher number on a tie", () => {
    const seats = row("F", [80, 80, 80, 80, 80]);
    seats[2].status = "booked"; // F3 taken
    expect(seatLabel(nearestFreeSeat(seats, seats[2])!)).toBe("F4");
  });
  it("skips taken, restricted and already-picked seats", () => {
    const seats = row("F", [80, 80, 80, 80, 80]);
    seats[3].status = "held";
    seats[1].restricted_view = true;
    // F3 is taken; F2 restricted, F4 held, F1 and F5 are 2 away: F5 wins the tie.
    expect(seatLabel(nearestFreeSeat(seats, seats[2])!)).toBe("F5");
    expect(seatLabel(nearestFreeSeat(seats, seats[2], new Set([seats[4].id]))!)).toBe("F1");
  });
  it("stays in the same row", () => {
    const seats = [...row("F", [80, 80], 1), ...row("G", [80, 80], 10)];
    seats[0].status = "booked";
    expect(seatLabel(nearestFreeSeat(seats, seats[0])!)).toBe("F2");
  });
  it("is null when the row is full", () => {
    const seats = row("F", [80, 80]);
    seats[0].status = "booked";
    seats[1].status = "booked";
    expect(nearestFreeSeat(seats, seats[0])).toBeNull();
  });
});

describe("lostSeats", () => {
  it("returns picked seats that are no longer available", () => {
    const seats = row("F", [80, 80, 80]);
    seats[1].status = "booked";
    expect(lostSeats([seats[0].id, seats[1].id], seats).map(seatLabel)).toEqual(["F2"]);
  });
});
