import type { ShowOut } from "@/api/types";
import { dayParts, istDayKey } from "./time";

export interface DateOption {
  key: string;
  dow: string;
  day: string;
}

export function citiesOf(shows: Pick<ShowOut, "city">[]): string[] {
  const set = new Set<string>();
  for (const s of shows) if (s.city) set.add(s.city);
  return [...set].sort();
}

export function dateOptions(shows: Pick<ShowOut, "starts_at">[]): DateOption[] {
  const seen = new Map<string, DateOption>();
  for (const s of [...shows].sort((a, b) => a.starts_at.localeCompare(b.starts_at))) {
    const key = istDayKey(s.starts_at);
    if (!seen.has(key)) seen.set(key, { key, ...dayParts(s.starts_at) });
  }
  return [...seen.values()];
}

export function filterShows<T extends Pick<ShowOut, "city" | "starts_at">>(
  shows: T[],
  city: string | null,
  dateKey: string | null,
): T[] {
  return shows.filter(
    (s) =>
      (city === null || s.city === city) &&
      (dateKey === null || istDayKey(s.starts_at) === dateKey),
  );
}

export function countText(n: number): string {
  return `${n} ${n === 1 ? "match" : "matches"}`;
}
