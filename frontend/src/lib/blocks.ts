import type { BlockOut } from "@/api/types";
import { allInPaise, formatInr } from "./money";

// Price-band colours, assigned by ascending all-in price.
export const BAND_COLORS = ["#5B8DEF", "#4FB3A9", "#C78BE0", "#E8906F", "#E8C27A"];
export const SOLD_OUT_COLOR = "#2A2F3A";

export interface PriceBand {
  paise: number;
  color: string;
}

export const blockAllIn = (b: BlockOut): number => allInPaise(b);

export function priceBands(blocks: BlockOut[]): PriceBand[] {
  const prices = [...new Set(blocks.map(blockAllIn))].sort((a, b) => a - b);
  return prices.map((paise, i) => ({
    paise,
    color: BAND_COLORS[Math.min(i, BAND_COLORS.length - 1)],
  }));
}

export function blockFill(b: BlockOut, bands: PriceBand[]): string {
  if (b.seats_left === 0) return SOLD_OUT_COLOR;
  return bands.find((x) => x.paise === blockAllIn(b))?.color ?? SOLD_OUT_COLOR;
}

/** A block is dimmed when it is sold out or is not the picked price. */
export function isDimmed(b: BlockOut, priceFilter: number | null): boolean {
  if (b.seats_left === 0) return true;
  return priceFilter !== null && blockAllIn(b) !== priceFilter;
}

export const levelLabel = (b: BlockOut): string =>
  b.level === "lower" ? "Lower" : "Upper";

export function blockAriaLabel(b: BlockOut): string {
  const name = `${b.stand_name} · ${levelLabel(b)}`;
  if (b.seats_left === 0) return `${name}, sold out`;
  const view = b.best_view_score === null ? "" : `, view ${b.best_view_score} out of 100`;
  return `${name}, ${formatInr(blockAllIn(b))}${view}, ${b.seats_left} left`;
}
