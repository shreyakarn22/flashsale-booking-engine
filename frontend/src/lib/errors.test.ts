import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/client";
import { mapHoldError } from "./errors";

const err = (status: number | null, code: string, details?: unknown, retry: number | null = null) =>
  new ApiError("x", status, code, details, retry);

describe("mapHoldError", () => {
  it("409 seat_held keeps the taken seat ids", () => {
    const f = mapHoldError(err(409, "seat_held", { seat_ids: [7, 9] }));
    expect(f.kind).toBe("taken");
    expect(f.seatIds).toEqual([7, 9]);
  });
  it("409 seat_already_booked is also 'taken'", () => {
    expect(mapHoldError(err(409, "seat_already_booked", { seat_ids: [3] })).kind).toBe("taken");
  });
  it("409 hold_limit_exceeded is the limit, not a taken seat", () => {
    const f = mapHoldError(err(409, "hold_limit_exceeded"));
    expect(f.kind).toBe("limit");
    expect(f.seatIds).toEqual([]);
  });
  it("410 is an expired hold", () => {
    expect(mapHoldError(err(410, "gone")).kind).toBe("expired");
  });
  it("429 carries Retry-After into the message", () => {
    const f = mapHoldError(err(429, "rate_limited", undefined, 12));
    expect(f.kind).toBe("rate_limited");
    expect(f.retryAfterSeconds).toBe(12);
    expect(f.message).toBe("Too many tries. Try again in 12 s.");
  });
  it("403 not_admitted sends you to the queue", () => {
    expect(mapHoldError(err(403, "not_admitted")).kind).toBe("not_admitted");
  });
  it("503 and a dead network are 'unavailable'", () => {
    expect(mapHoldError(err(503, "redis_unavailable")).kind).toBe("unavailable");
    expect(mapHoldError(err(null, "network_error")).kind).toBe("unavailable");
  });
  it("anything else is 'other'", () => {
    expect(mapHoldError(new Error("boom")).kind).toBe("other");
    expect(mapHoldError(err(422, "validation_error")).kind).toBe("other");
  });
  it("ignores a malformed details payload", () => {
    expect(mapHoldError(err(409, "seat_held", { seat_ids: "7" })).seatIds).toEqual([]);
  });
});
