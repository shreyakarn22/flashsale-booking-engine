import type { SeatOut } from "@/api/types";

// One UI state per seat. Shape AND colour differ so the map reads in greyscale.
export type SeatUiState = "free" | "best" | "restricted" | "held" | "sold" | "yours";

export const BEST_VIEW_FRACTION = 0.15;

/**
 * The score a free seat must reach to get a star: sort the non-restricted
 * scores high to low and take the one at index floor(0.15 * n). Ties are
 * included by the caller using `>=`. Null when the block has no scores.
 */
export function bestViewCut(seats: SeatOut[]): number | null {
  const scores = seats
    .filter((s) => !s.restricted_view && s.view_score !== null)
    .map((s) => s.view_score as number)
    .sort((a, b) => b - a);
  if (scores.length === 0) return null;
  return scores[Math.floor(BEST_VIEW_FRACTION * scores.length)];
}

export interface SeatStateInput {
  seat: SeatOut;
  selected: ReadonlySet<number>; // picked but not held yet
  held: ReadonlySet<number>; // in my live hold
  showBest: boolean; // the "Highlight best views" switch
  cut: number | null;
}

export function seatUiState({ seat, selected, held, showBest, cut }: SeatStateInput): SeatUiState {
  if (selected.has(seat.id) || held.has(seat.id)) return "yours";
  if (seat.status === "booked") return "sold";
  if (seat.status === "held") return "held";
  if (seat.restricted_view) return "restricted";
  if (showBest && cut !== null && seat.view_score !== null && seat.view_score >= cut) {
    return "best";
  }
  return "free";
}

/** True when the seat is in the top slice, whatever its current state. */
export function isBestView(seat: SeatOut, cut: number | null): boolean {
  return !seat.restricted_view && cut !== null && seat.view_score !== null && seat.view_score >= cut;
}

export const isTaken = (s: SeatOut): boolean => s.status !== "available";
