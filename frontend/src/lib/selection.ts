import type { SeatOut } from "@/api/types";
export const MAX_SEATS = 6;

export interface ToggleResult {
  selected: number[];
  rejected: "limit" | null;
}

/** Tap toggles a seat. A 7th seat is refused and the selection is unchanged. */
export function toggleSeat(selected: number[], seatId: number, max = MAX_SEATS): ToggleResult {
  if (selected.includes(seatId)) {
    return { selected: selected.filter((id) => id !== seatId), rejected: null };
  }
  if (selected.length >= max) return { selected, rejected: "limit" };
  return { selected: [...selected, seatId], rejected: null };
}

/**
 * The nearest free seat in the same row as `taken`, for the "Take F8" toast.
 * Never a restricted, held, sold or already-picked seat. On a tie the higher
 * seat number wins (F7 taken, F6 and F8 both free -> F8).
 */
export function nearestFreeSeat(
  seats: SeatOut[],
  taken: SeatOut,
  alreadyPicked: ReadonlySet<number> = new Set(),
): SeatOut | null {
  let best: SeatOut | null = null;
  let bestGap = Infinity;
  for (const s of seats) {
    if (s.block_code !== taken.block_code || s.row_label !== taken.row_label) continue;
    if (s.id === taken.id || s.status !== "available" || s.restricted_view) continue;
    if (alreadyPicked.has(s.id) || s.seat_number === null || taken.seat_number === null) continue;
    const gap = Math.abs(s.seat_number - taken.seat_number);
    if (gap < bestGap || (gap === bestGap && s.seat_number > (best?.seat_number ?? 0))) {
      best = s;
      bestGap = gap;
    }
  }
  return best;
}

export const seatLabel = (s: SeatOut): string => `${s.row_label}${s.seat_number}`;

/** Selected seats that are no longer free, for the "someone just took F7" case. */
export function lostSeats(selected: number[], seats: SeatOut[]): SeatOut[] {
  const byId = new Map(seats.map((s) => [s.id, s]));
  return selected.map((id) => byId.get(id)).filter((s): s is SeatOut => !!s && s.status !== "available");
}
