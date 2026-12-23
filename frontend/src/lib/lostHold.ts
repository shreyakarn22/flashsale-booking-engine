import type { SeatOut } from "@/api/types";

export interface LostHoldInput {
  heldSeatIds: number[];
  seats: Pick<SeatOut, "id" | "status">[];
  /** False when Redis was down: then "not held" means nothing. */
  holdsKnown: boolean;
  /** When this seat map was fetched (local ms). */
  mapUpdatedAtMs: number;
  /** When the hold was made (local ms). An older map cannot show it yet. */
  holdCreatedAtMs: number;
  /** A payment is processing or done: seats may be mid-booking, not lost. */
  paymentInFlight: boolean;
}

/**
 * A hold is all-or-nothing, so if any of my held seats no longer shows as
 * "held" in a fresh seat map, the hold is gone (expired or released).
 */
export function isHoldLost(i: LostHoldInput): boolean {
  if (i.paymentInFlight || !i.holdsKnown) return false;
  if (i.heldSeatIds.length === 0 || i.seats.length === 0) return false;
  if (i.mapUpdatedAtMs < i.holdCreatedAtMs) return false;
  const status = new Map(i.seats.map((s) => [s.id, s.status]));
  return i.heldSeatIds.some((id) => status.get(id) !== "held");
}
