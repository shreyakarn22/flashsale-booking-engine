import { apiFetch, apiFetchWithMeta } from "./client";
import { parseSeatChange } from "@/lib/seatEvents";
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
    stream: (id, h) => {
      // EventSource sends no custom headers and reconnects by itself; the
      // reconnect policy lives in lib/seatStream.ts, so close on every error.
      const es = new EventSource(`/api/shows/${id}/seats/stream`);
      es.onopen = () => h.onOpen();
      es.onerror = () => h.onError();
      es.addEventListener("snapshot", (e) => {
        try {
          h.onSnapshot(JSON.parse((e as MessageEvent<string>).data) as SeatMapOut);
        } catch {
          h.onError();
        }
      });
      es.addEventListener("seats", (e) => {
        const change = parseSeatChange((e as MessageEvent<string>).data);
        if (change) h.onSeats(change);
      });
      return () => es.close();
    },
  },
  queue: {
    join: async (id, userId) => {
      const { data, serverDate } = await apiFetchWithMeta<QueueOut>(`/shows/${id}/queue`, json({ user_id: userId }));
      return { ...data, serverDate };
    },
    status: async (id, userId) => {
      const { data, serverDate } = await apiFetchWithMeta<QueueOut>(`/shows/${id}/queue/${encodeURIComponent(userId)}`);
      return { ...data, serverDate };
    },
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
