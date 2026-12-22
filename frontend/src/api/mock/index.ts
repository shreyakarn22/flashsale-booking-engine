import { ApiError } from "../client";
import type { Apis } from "../interfaces";
import type { SeatMapOut } from "../types";
import { MOCK_BLOCKS, MOCK_SHOWS, MOCK_STATS, mockDetail } from "./fixtures";
import { buildMockSeats } from "./seats";

const HOLD_TTL_MS = 5 * 60 * 1000;

// The mocks follow the backend's rules: at most 6 seats per user, all or
// nothing, a 5-minute TTL, 409 with the taken seat ids.
export function createMockApis(): Apis {
  const seats = buildMockSeats(MOCK_BLOCKS);
  const heldBy = new Map<number, { token: string; expiresAt: number }>();
  const holds = new Map<string, { userId: string; seatIds: number[] }>();
  const keys = new Map<string, string>(); // idempotency key -> token
  let queuePos = 3;
  let tokenN = 0;

  const sweep = () => {
    const now = Date.now();
    for (const [id, h] of heldBy) {
      if (h.expiresAt <= now) {
        heldBy.delete(id);
        holds.delete(h.token);
      }
    }
  };

  return {
    shows: {
      list: async () => MOCK_SHOWS,
      detail: async (id) => {
        const show = MOCK_SHOWS.find((s) => s.id === id);
        if (!show) throw new ApiError("Show not found", 404, "show_not_found");
        return mockDetail(show);
      },
    },
    queueStats: { get: async () => MOCK_STATS },
    seats: {
      map: async (): Promise<SeatMapOut> => {
        sweep();
        return {
          holds_known: true,
          seats: seats.map((s) => ({
            ...s,
            status: heldBy.has(s.id) ? "held" : s.status,
          })),
        };
      },
    },
    queue: {
      join: async () => ({ status: queuePos > 0 ? "waiting" : "admitted", position: queuePos || null }),
      status: async () => {
        queuePos = Math.max(0, queuePos - 1);
        return { status: queuePos > 0 ? "waiting" : "admitted", position: queuePos || null };
      },
    },
    holds: {
      create: async ({ seatIds, userId, idempotencyKey }) => {
        sweep();
        const again = keys.get(idempotencyKey);
        if (again) {
          const h = holds.get(again);
          const exp = heldBy.get(h?.seatIds[0] ?? -1)?.expiresAt ?? Date.now();
          if (h) {
            return {
              hold: { token: again, expires_at: new Date(exp).toISOString(), seat_ids: h.seatIds },
              serverDate: new Date().toUTCString(),
            };
          }
        }
        const mine = [...holds.values()].filter((h) => h.userId === userId).flatMap((h) => h.seatIds);
        if (mine.length + seatIds.length > 6) {
          throw new ApiError("Too many seats", 409, "hold_limit_exceeded");
        }
        const taken = seatIds.filter((id) => seats.find((s) => s.id === id)?.status === "booked" || heldBy.has(id));
        if (taken.length > 0) {
          throw new ApiError("Seats taken", 409, "seat_held", { seat_ids: taken });
        }
        const token = `mock-hold-${++tokenN}`;
        const expiresAt = Date.now() + HOLD_TTL_MS;
        seatIds.forEach((id) => heldBy.set(id, { token, expiresAt }));
        holds.set(token, { userId, seatIds });
        keys.set(idempotencyKey, token);
        return {
          hold: { token, expires_at: new Date(expiresAt).toISOString(), seat_ids: seatIds },
          serverDate: new Date().toUTCString(),
        };
      },
      release: async (token) => {
        const h = holds.get(token);
        h?.seatIds.forEach((id) => heldBy.delete(id));
        holds.delete(token);
      },
    },
  };
}
