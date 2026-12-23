import { describe, expect, it } from "vitest";
import type { SeatChange, SeatMapOut } from "@/api/types";
import { applySeatEvent, parseSeatChange } from "./seatEvents";
import { seat } from "./seat-fixtures";

const map = (...statuses: Array<"available" | "held" | "booked">): SeatMapOut => ({
  holds_known: true,
  seats: statuses.map((status, i) => seat({ id: i + 1, status })),
});
const change = (status: SeatChange["status"], ...ids: number[]): SeatChange => ({
  type: "seats",
  show_id: 1,
  status,
  seat_ids: ids,
});
const statuses = (m: SeatMapOut) => m.seats.map((s) => s.status);

describe("applySeatEvent", () => {
  it("sets the status of the listed seats and leaves the others alone", () => {
    const out = applySeatEvent(map("available", "available", "available"), change("held", 1, 3));
    expect(statuses(out)).toEqual(["held", "available", "held"]);
  });

  it("does not change the input map", () => {
    const before = map("available", "available");
    applySeatEvent(before, change("held", 1));
    expect(statuses(before)).toEqual(["available", "available"]);
  });

  it("booked is final: a late held or available never undoes it", () => {
    const m = map("booked", "available");
    expect(statuses(applySeatEvent(m, change("held", 1)))).toEqual(["booked", "available"]);
    expect(statuses(applySeatEvent(m, change("available", 1)))).toEqual(["booked", "available"]);
  });

  it("held then available frees a seat; available then held holds it", () => {
    let m = map("available");
    m = applySeatEvent(m, change("held", 1));
    expect(statuses(m)).toEqual(["held"]);
    m = applySeatEvent(m, change("available", 1));
    expect(statuses(m)).toEqual(["available"]);
  });

  it("held then booked applies: a payment that succeeds turns my held seat into a sold one", () => {
    const m = applySeatEvent(map("available"), change("held", 1));
    expect(statuses(applySeatEvent(m, change("booked", 1)))).toEqual(["booked"]);
  });

  it("a duplicate event is harmless", () => {
    const once = applySeatEvent(map("available"), change("held", 1));
    expect(applySeatEvent(once, change("held", 1))).toEqual(once);
  });

  it("an unknown seat id is ignored", () => {
    expect(statuses(applySeatEvent(map("available"), change("held", 99)))).toEqual(["available"]);
  });

  it("keeps holds_known", () => {
    expect(applySeatEvent({ ...map("available"), holds_known: false }, change("held", 1)).holds_known).toBe(false);
  });
});

describe("parseSeatChange", () => {
  it("parses a good event", () => {
    expect(parseSeatChange('{"type": "seats", "show_id": 1, "status": "held", "seat_ids": [4, 5]}')).toEqual(
      change("held", 4, 5),
    );
  });
  it.each([
    "not json",
    "null",
    '{"type": "other", "show_id": 1, "status": "held", "seat_ids": [1]}',
    '{"type": "seats", "show_id": 1, "status": "gone", "seat_ids": [1]}',
    '{"type": "seats", "show_id": 1, "status": "held", "seat_ids": "1"}',
  ])("rejects %s", (raw) => {
    expect(parseSeatChange(raw)).toBeNull();
  });
});
