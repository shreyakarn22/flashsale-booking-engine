import type { BlockOut, SeatOut } from "@/api/types";
import { allInPaise } from "./money";

export interface Run {
  blockCode: string;
  row: string;
  seatIds: number[];
  firstNumber: number;
  lastNumber: number;
  avgScore: number;
}

const rowKey = (s: SeatOut) => `${s.block_code}|${s.row_label}`;

const usable = (s: SeatOut) =>
  s.status === "available" && !s.restricted_view && s.view_score !== null && s.seat_number !== null;

/**
 * Best run of `n` side-by-side free seats in one row (rows have no aisle, so
 * "side by side" means consecutive seat numbers). Restricted seats are never
 * suggested. Highest average view wins; the earlier row and seat win a tie.
 * `maxPaise` is the all-in budget per ticket.
 */
export function findBestRun(seats: SeatOut[], n: number, maxPaise: number | null = null): Run | null {
  const rows = new Map<string, SeatOut[]>();
  for (const s of seats) {
    if (!usable(s)) continue;
    if (maxPaise !== null && allInPaise(s) > maxPaise) continue;
    const k = rowKey(s);
    rows.set(k, [...(rows.get(k) ?? []), s]);
  }
  let best: Run | null = null;
  // Row order must not depend on the order the API sent the seats in.
  const ordered = [...rows.entries()].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  for (const [, list] of ordered) {
    list.sort((a, b) => (a.seat_number as number) - (b.seat_number as number));
    for (let i = 0; i + n <= list.length; i++) {
      const window = list.slice(i, i + n);
      const adjacent = window.every(
        (s, j) => j === 0 || (s.seat_number as number) === (window[j - 1].seat_number as number) + 1,
      );
      if (!adjacent) continue;
      const avg = window.reduce((sum, s) => sum + (s.view_score as number), 0) / n;
      if (best === null || avg > best.avgScore) {
        best = {
          blockCode: window[0].block_code as string,
          row: window[0].row_label as string,
          seatIds: window.map((s) => s.id),
          firstNumber: window[0].seat_number as number,
          lastNumber: window[n - 1].seat_number as number,
          avgScore: avg,
        };
      }
    }
  }
  return best;
}

/** Best run across every block in the budget (tie: the first block listed wins). */
export function findBestAcrossBlocks(
  seats: SeatOut[],
  blocks: BlockOut[],
  n: number,
  maxPaise: number | null,
): Run | null {
  let best: Run | null = null;
  for (const b of blocks) {
    const run = findBestRun(
      seats.filter((s) => s.block_code === b.block_code),
      n,
      maxPaise,
    );
    if (run && (best === null || run.avgScore > best.avgScore)) best = run;
  }
  return best;
}

export type DimReason = "sold_out" | "over_budget" | "no_n_together";

/** Why a block is dimmed on the stadium step, or null when it is not. */
export function dimReason(
  block: BlockOut,
  seats: SeatOut[] | undefined,
  n: number,
  maxPaise: number | null,
): DimReason | null {
  if (block.seats_left === 0) return "sold_out";
  if (maxPaise !== null && allInPaise(block) > maxPaise) return "over_budget";
  // Without the seat map we cannot say a block lacks N together, so do not dim.
  if (seats && findBestRun(seats.filter((s) => s.block_code === block.block_code), n) === null) {
    return "no_n_together";
  }
  return null;
}

export function describeRun(run: Run, stand: string, levelLabel: string): string {
  const seats =
    run.firstNumber === run.lastNumber
      ? `${run.row}${run.firstNumber}`
      : `${run.row}${run.firstNumber}–${run.lastNumber}`;
  return `${stand} · ${levelLabel}, ${seats} · view ${Math.round(run.avgScore)}/100`;
}
