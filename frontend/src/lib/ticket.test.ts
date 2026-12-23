import { describe, expect, it } from "vitest";
import type { BookingOut, OrderSeatOut } from "@/api/types";
import { bookingIcs, orderSeatLabel, sortOrderSeats } from "./ticket";

const seat = (id: number, block: string, row: string, n: number): OrderSeatOut => ({
  booking_id: "b",
  seat_id: id,
  seat_no: `${block}-${row}${n}`,
  tier: "t",
  block_code: block,
  stand_name: "North",
  level: "lower",
  row_label: row,
  seat_number: n,
});

describe("sortOrderSeats", () => {
  it("sorts by block, row, then seat number (numerically, not as text)", () => {
    const sorted = sortOrderSeats([seat(1, "S.L", "A", 1), seat(2, "N.L", "B", 2), seat(3, "N.L", "A", 10), seat(4, "N.L", "A", 2)]);
    expect(sorted.map((s) => s.seat_id)).toEqual([4, 3, 2, 1]);
  });
  it("does not change the input array", () => {
    const input = [seat(2, "N.L", "B", 2), seat(1, "N.L", "A", 1)];
    sortOrderSeats(input);
    expect(input.map((s) => s.seat_id)).toEqual([2, 1]);
  });
});

describe("orderSeatLabel", () => {
  it("is Row · Seat, or the seat_no when the layout is unknown", () => {
    expect(orderSeatLabel(seat(1, "N.L", "C", 7))).toBe("Row C · Seat 7");
    expect(orderSeatLabel({ ...seat(1, "N.L", "C", 7), row_label: null, seat_number: null })).toBe("N.L-C7");
  });
});

describe("bookingIcs", () => {
  it("names the match, venue and every seat", () => {
    const b = {
      id: "b-1",
      match: { name: "MI vs CSK", starts_at: "2026-12-23T14:00:00Z", venue_name: "Wankhede", city: "Mumbai" },
      seats: [seat(2, "N.L", "A", 2), seat(1, "N.L", "A", 1)],
    } as unknown as BookingOut;
    const text = bookingIcs(b, "2026-12-22T00:00:00Z");
    expect(text).toContain("SUMMARY:MI vs CSK");
    expect(text).toContain("LOCATION:Wankhede\\, Mumbai");
    expect(text.replace(/\r\n /g, "")).toContain("Seats: N.L Row A · Seat 1\\; N.L Row A · Seat 2");
    expect(text).toContain("UID:b-1@flashsale");
  });
});
