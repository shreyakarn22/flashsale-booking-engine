import type { Apis } from "./interfaces";
import { liveApis } from "./live";
import { parseLiveGroups, pick } from "./live-groups";
import { createMockApis } from "./mock";

// Chooses live or mock per group from NEXT_PUBLIC_LIVE_GROUPS.
export function createApis(raw: string | undefined): Apis {
  const live = parseLiveGroups(raw);
  const mock = createMockApis();
  return {
    shows: pick("shows", live, liveApis.shows, mock.shows),
    queueStats: pick("queue-stats", live, liveApis.queueStats, mock.queueStats),
    seats: pick("seats", live, liveApis.seats, mock.seats),
    queue: pick("queue", live, liveApis.queue, mock.queue),
    holds: pick("holds", live, liveApis.holds, mock.holds),
    payments: pick("payments", live, liveApis.payments, mock.payments),
    bookings: pick("bookings", live, liveApis.bookings, mock.bookings),
  };
}

export const defaultApis = (): Apis =>
  createApis(process.env.NEXT_PUBLIC_LIVE_GROUPS);
