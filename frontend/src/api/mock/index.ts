import { ApiError } from "../client";
import type { Apis, SeatStreamHandlers } from "../interfaces";
import type { AttemptOut, BookingOut, PaymentOut, SeatMapOut } from "../types";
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

  // Payments (same rules as Block C1): one payment per hold, a retry with the
  // same key and body adds an attempt, success books the seats, a payment for
  // a hold that already ended needs a refund.
  interface MockPayment {
    out: PaymentOut;
    holdToken: string;
    seatIds: number[];
  }
  const payments = new Map<string, MockPayment>();
  const paymentKeys = new Map<string, { holdToken: string; paymentId: string }>();
  const attemptOwner = new Map<string, string>(); // attempt id -> payment id
  const bookings = new Map<string, BookingOut>();

  // Live seat stream (same messages as the backend's SSE): who is listening.
  const streams = new Set<SeatStreamHandlers>();
  const emit = (status: "held" | "available" | "booked", ids: number[]) => {
    if (ids.length === 0) return;
    streams.forEach((h) => h.onSeats({ type: "seats", show_id: 1, status, seat_ids: ids }));
  };

  const sweep = () => {
    const now = Date.now();
    const freed: number[] = [];
    for (const [id, h] of heldBy) {
      if (h.expiresAt <= now) {
        heldBy.delete(id);
        holds.delete(h.token);
        freed.push(id);
      }
    }
    emit("available", freed);
  };

  const snapshot = (): SeatMapOut => {
    sweep();
    return {
      holds_known: true,
      seats: seats.map((s) => ({
        ...s,
        status: heldBy.has(s.id) ? "held" : s.status,
      })),
    };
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
      map: async () => snapshot(),
      stream: (_showId, h) => {
        let closed = false;
        const listener: SeatStreamHandlers = {
          onOpen: () => h.onOpen(),
          onSnapshot: (m) => h.onSnapshot(m),
          onSeats: (c) => h.onSeats(c),
          onError: () => h.onError(),
        };
        // Like a real connection: open, then the snapshot, then changes.
        setTimeout(() => {
          if (closed) return;
          h.onOpen();
          h.onSnapshot(snapshot());
          streams.add(listener);
        }, 0);
        return () => {
          closed = true;
          streams.delete(listener);
        };
      },
    },
    queue: {
      join: async () => ({ status: queuePos > 0 ? "waiting" : "admitted", position: queuePos || null, admitted_until: queuePos > 0 ? null : new Date(Date.now() + 120000).toISOString() }),
      status: async () => {
        queuePos = Math.max(0, queuePos - 1);
        return { status: queuePos > 0 ? "waiting" : "admitted", position: queuePos || null, admitted_until: queuePos > 0 ? null : new Date(Date.now() + 120000).toISOString() };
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
        emit("held", seatIds);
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
        emit("available", h?.seatIds ?? []);
      },
    },
    payments: {
      create: async ({ holdToken, idempotencyKey }) => {
        sweep();
        const known = paymentKeys.get(idempotencyKey);
        if (known) {
          if (known.holdToken !== holdToken) {
            throw new ApiError("Idempotency key reused with a different body", 422, "idempotency_conflict");
          }
          const p = payments.get(known.paymentId)!;
          if (p.out.status === "succeeded" || p.out.status === "needs_refund") {
            return paymentCreated(p.out);
          }
          if (!holds.has(holdToken)) throw new ApiError("Hold expired", 410, "hold_expired");
          // A replay while an attempt is still pending changes nothing; after
          // a failure it adds a new attempt under the same payment.
          if (p.out.status === "awaiting_retry") {
            const attempt = newAttempt();
            attemptOwner.set(attempt.id, p.out.payment_id);
            p.out.attempts.push(attempt);
            p.out.status = "pending";
          }
          return paymentCreated(p.out);
        }
        const hold = holds.get(holdToken);
        if (!hold) throw new ApiError("Hold expired", 410, "hold_expired");
        const amount = hold.seatIds.reduce((sum, id) => {
          const s = seats.find((x) => x.id === id)!;
          return sum + s.price_paise + s.fee_paise;
        }, 0);
        const attempt = newAttempt();
        const out: PaymentOut = {
          payment_id: crypto.randomUUID(),
          status: "pending",
          amount_paise: amount,
          show_id: 1,
          seat_ids: hold.seatIds,
          hold_expires_at: new Date(heldBy.get(hold.seatIds[0])?.expiresAt ?? Date.now()).toISOString(),
          attempts: [attempt],
          booking_id: null,
        };
        payments.set(out.payment_id, { out, holdToken, seatIds: hold.seatIds });
        paymentKeys.set(idempotencyKey, { holdToken, paymentId: out.payment_id });
        attemptOwner.set(attempt.id, out.payment_id);
        return paymentCreated(out);
      },
      get: async (paymentId) => {
        sweep();
        const p = payments.get(paymentId);
        if (!p) throw new ApiError("Payment not found", 404, "payment_not_found");
        return structuredClone(p.out);
      },
      mockComplete: async (attemptId, outcome) => {
        sweep();
        const p = payments.get(attemptOwner.get(attemptId) ?? "");
        const attempt = p?.out.attempts.find((a) => a.id === attemptId);
        if (!p || !attempt) throw new ApiError("Attempt not found", 404, "attempt_not_found");
        if (attempt.status !== "pending") throw new ApiError("Attempt already finished", 409, "attempt_finished");
        if (outcome === "pending_forever") return;
        attempt.finished_at = new Date().toISOString();
        const holdAlive = holds.has(p.holdToken);
        if (outcome === "fail") {
          attempt.status = "failed";
          p.out.status = holdAlive ? "awaiting_retry" : "failed";
          return;
        }
        attempt.status = "succeeded";
        if (!holdAlive) {
          p.out.status = "needs_refund";
          return;
        }
        p.seatIds.forEach((id) => {
          const seat = seats.find((s) => s.id === id)!;
          seat.status = "booked";
          heldBy.delete(id);
        });
        holds.delete(p.holdToken);
        emit("booked", p.seatIds);
        const booking = buildBooking(p);
        bookings.set(booking.id, booking);
        p.out.status = "succeeded";
        p.out.booking_id = booking.id;
      },
    },
    bookings: {
      get: async (id) => {
        const b = bookings.get(id);
        if (!b) throw new ApiError("Booking not found", 404, "booking_not_found");
        return structuredClone(b);
      },
    },
  };

  function newAttempt(): AttemptOut {
    return { id: crypto.randomUUID(), status: "pending", created_at: new Date().toISOString(), finished_at: null };
  }

  function paymentCreated(out: PaymentOut) {
    return {
      payment_id: out.payment_id,
      gateway_session_id: out.attempts[out.attempts.length - 1].id,
      amount_paise: out.amount_paise,
      hold_expires_at: out.hold_expires_at,
    };
  }

  function buildBooking(p: MockPayment): BookingOut {
    const show = MOCK_SHOWS.find((s) => s.id === p.out.show_id)!;
    const id = crypto.randomUUID();
    const picked = p.seatIds.map((sid) => seats.find((s) => s.id === sid)!);
    return {
      id,
      show_id: show.id,
      seat_id: picked[0].id,
      user_id: "mock",
      status: "confirmed",
      payment_id: p.out.payment_id,
      match: {
        show_id: show.id,
        name: show.name,
        home_team: show.home_team,
        away_team: show.away_team,
        starts_at: show.starts_at,
        venue_name: show.venue_name,
        city: show.city,
      },
      seats: picked.map((s) => ({
        booking_id: id,
        seat_id: s.id,
        seat_no: s.seat_no,
        tier: s.tier,
        block_code: s.block_code,
        stand_name: MOCK_BLOCKS.find((b) => b.block_code === s.block_code)?.stand_name ?? null,
        level: s.level,
        row_label: s.row_label,
        seat_number: s.seat_number,
      })),
      total_paise: p.out.amount_paise,
      qr_payload: `flashsale:booking:${id}`,
    };
  }
}
