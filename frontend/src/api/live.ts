import { apiFetch, apiFetchWithMeta } from "./client";
import type { Apis } from "./interfaces";
import type {
  BookingOut,
  HoldCreated,
  PaymentCreated,
  PaymentOut,
  QueueOut,
  QueueStatsOut,
  SeatMapOut,
  ShowDetailOut,
  ShowOut,
} from "./types";

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const liveApis: Apis = {
  shows: {
    list: () => apiFetch<ShowOut[]>("/shows"),
    detail: (id) => apiFetch<ShowDetailOut>(`/shows/${id}`),
  },
  queueStats: {
    get: (id) => apiFetch<QueueStatsOut>(`/shows/${id}/queue/stats`),
  },
  seats: {
    map: (id) => apiFetch<SeatMapOut>(`/shows/${id}/seats`),
  },
  queue: {
    join: (id, userId) => apiFetch<QueueOut>(`/shows/${id}/queue`, json({ user_id: userId })),
    status: (id, userId) =>
      apiFetch<QueueOut>(`/shows/${id}/queue/${encodeURIComponent(userId)}`),
  },
  holds: {
    create: async ({ showId, seatIds, userId, idempotencyKey }) => {
      const init = json({ show_id: showId, seat_ids: seatIds, user_id: userId });
      const { data, serverDate } = await apiFetchWithMeta<HoldCreated>("/holds", {
        ...init,
        headers: { ...(init.headers as Record<string, string>), "Idempotency-Key": idempotencyKey },
      });
      return { hold: data, serverDate };
    },
    release: async (token) => {
      await apiFetch<void>(`/holds/${encodeURIComponent(token)}`, { method: "DELETE" });
    },
  },
  payments: {
    create: ({ holdToken, idempotencyKey }) => {
      const init = json({ hold_token: holdToken });
      return apiFetch<PaymentCreated>("/payments", {
        ...init,
        headers: { ...(init.headers as Record<string, string>), "Idempotency-Key": idempotencyKey },
      });
    },
    get: (id) => apiFetch<PaymentOut>(`/payments/${encodeURIComponent(id)}`),
    mockComplete: async (attemptId, outcome) => {
      await apiFetch<unknown>(
        `/mock-gateway/attempts/${encodeURIComponent(attemptId)}/complete`,
        json({ outcome }),
      );
    },
  },
  bookings: {
    get: (id) => apiFetch<BookingOut>(`/bookings/${encodeURIComponent(id)}`),
  },
};
