// Test and mock helper: a SeatOut with sensible defaults.
import type { SeatOut } from "@/api/types";

export function seat(over: Partial<SeatOut> = {}): SeatOut {
  return {
    id: 1,
    seat_no: "N.L-A1",
    tier: "premium",
    price_paise: 695000,
    fee_paise: 69500,
    status: "available",
    block_code: "N.L",
    level: "lower",
    row_label: "A",
    seat_number: 1,
    view_score: 80,
    restricted_view: false,
    ...over,
  };
}

/** A row of `scores.length` seats, seat numbers 1.., ids from `firstId`. */
export function row(label: string, scores: number[], firstId = 1, over: Partial<SeatOut> = {}): SeatOut[] {
  return scores.map((v, i) =>
    seat({ id: firstId + i, row_label: label, seat_number: i + 1, view_score: v, ...over }),
  );
}
