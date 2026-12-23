import { describe, expect, it } from "vitest";
import type { SeatOut } from "@/api/types";
import { isHoldLost } from "./lostHold";

const seat = (id: number, status: SeatOut["status"]) => ({ id, status }) as SeatOut;
const base = {
  heldSeatIds: [1, 2],
  holdsKnown: true,
  mapUpdatedAtMs: 10_000,
  holdCreatedAtMs: 5_000,
  paymentInFlight: false,
};

describe("isHoldLost", () => {
  it("is fine while all my seats show as held", () => {
    expect(isHoldLost({ ...base, seats: [seat(1, "held"), seat(2, "held")] })).toBe(false);
  });
  it("is lost when my seats show as available", () => {
    expect(isHoldLost({ ...base, seats: [seat(1, "available"), seat(2, "available")] })).toBe(true);
  });
  it("is lost when only one of my seats is no longer held", () => {
    expect(isHoldLost({ ...base, seats: [seat(1, "held"), seat(2, "booked")] })).toBe(true);
  });
  it("is lost when a seat is missing from the map", () => {
    expect(isHoldLost({ ...base, seats: [seat(1, "held")] })).toBe(true);
  });
  it("never says lost when holds are unknown (Redis down)", () => {
    expect(isHoldLost({ ...base, holdsKnown: false, seats: [seat(1, "available"), seat(2, "available")] })).toBe(false);
  });
  it("ignores a map fetched before the hold was made", () => {
    expect(
      isHoldLost({ ...base, mapUpdatedAtMs: 4_000, seats: [seat(1, "available"), seat(2, "available")] }),
    ).toBe(false);
  });
  it("ignores the map while a payment is in flight or done", () => {
    expect(
      isHoldLost({ ...base, paymentInFlight: true, seats: [seat(1, "booked"), seat(2, "booked")] }),
    ).toBe(false);
  });
  it("has no opinion without seats or a hold", () => {
    expect(isHoldLost({ ...base, seats: [] })).toBe(false);
    expect(isHoldLost({ ...base, heldSeatIds: [], seats: [seat(1, "available")] })).toBe(false);
  });
});
