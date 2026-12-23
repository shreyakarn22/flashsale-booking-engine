import type { SeatChange, SeatMapOut } from "@/api/types";

const STATUSES = new Set(["available", "held", "booked"]);

/** Reads one `seats` event. Anything that is not exactly that shape is null (ignored). */
export function parseSeatChange(raw: string): SeatChange | null {
  let v: unknown;
  try {
    v = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof v !== "object" || v === null) return null;
  const e = v as Record<string, unknown>;
  if (e.type !== "seats" || typeof e.show_id !== "number") return null;
  if (typeof e.status !== "string" || !STATUSES.has(e.status)) return null;
  if (!Array.isArray(e.seat_ids) || !e.seat_ids.every((n) => typeof n === "number")) return null;
  return e as unknown as SeatChange;
}

/**
 * Apply one change to a seat map and return a new map. The event says what
 * the seats are now, so repeating it is harmless. `booked` is final: a late or
 * out-of-order held/available never un-books a seat.
 */
export function applySeatEvent(map: SeatMapOut, ev: SeatChange): SeatMapOut {
  const ids = new Set(ev.seat_ids);
  return {
    ...map,
    seats: map.seats.map((s) =>
      ids.has(s.id) && s.status !== "booked" && s.status !== ev.status ? { ...s, status: ev.status } : s,
    ),
  };
}

/** True when the event takes one of the given seats out of `held` (a lost hold). */
export function leavesHeld(map: SeatMapOut, ev: SeatChange): boolean {
  if (ev.status === "held") return false;
  const ids = new Set(ev.seat_ids);
  return map.seats.some((s) => ids.has(s.id) && s.status === "held");
}
