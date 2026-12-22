// Mock seat map: 5 rows (A-E) per block, 7-10 seats each, like the C0 seed.
import type { BlockOut, SeatOut } from "../types";

const ROW_LENGTHS = [7, 8, 9, 10, 8];
const LABELS = ["A", "B", "C", "D", "E"];

// A simple view-score shape: best in the middle of the middle rows, and the
// first seat of row A is restricted (sight screen). Mock data only.
function score(rowIndex: number, n: number, i: number, best: number): number {
  const mid = (n - 1) / 2;
  const sideLoss = Math.abs(i - mid) * 3;
  const rowLoss = Math.abs(rowIndex - 2) * 2;
  return Math.max(10, Math.round(best - sideLoss - rowLoss));
}

export function buildMockSeats(blocks: BlockOut[]): SeatOut[] {
  const seats: SeatOut[] = [];
  let id = 1;
  for (const b of blocks) {
    LABELS.forEach((label, r) => {
      const n = ROW_LENGTHS[r];
      for (let i = 0; i < n; i++) {
        seats.push({
          id: id++,
          seat_no: `${b.block_code}-${label}${i + 1}`,
          tier: "mock",
          price_paise: b.price_paise,
          fee_paise: b.fee_paise,
          status: "available",
          block_code: b.block_code,
          level: b.level,
          row_label: label,
          seat_number: i + 1,
          view_score: score(r, n, i, b.best_view_score ?? 80),
          restricted_view: r === 0 && i === 0,
        });
      }
    });
  }
  return seats;
}
