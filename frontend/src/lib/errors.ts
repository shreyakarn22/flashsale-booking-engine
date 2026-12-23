import { ApiError } from "@/api/client";

// Turns a failed hold/release/queue call into what the screen should do.
export type HoldFailureKind =
  | "taken" // 409 seat_held / seat_already_booked
  | "limit" // 409 hold_limit_exceeded
  | "expired" // 410
  | "rate_limited" // 429
  | "not_admitted" // 403
  | "unavailable" // 503 or the server could not be reached
  | "other";

export interface HoldFailure {
  kind: HoldFailureKind;
  message: string;
  /** Seats the server said are taken (409). */
  seatIds: number[];
  retryAfterSeconds: number | null;
}

function seatIdsFrom(details: unknown): number[] {
  const ids = (details as { seat_ids?: unknown } | null | undefined)?.seat_ids;
  return Array.isArray(ids) ? ids.filter((x): x is number => typeof x === "number") : [];
}

export function mapHoldError(err: unknown): HoldFailure {
  const none = { seatIds: [] as number[], retryAfterSeconds: null };
  if (!(err instanceof ApiError)) {
    return { kind: "other", message: "Something went wrong. Please try again.", ...none };
  }
  if (err.status === null || err.status === 503) {
    return {
      kind: "unavailable",
      message: "Seat holds are temporarily unavailable. Nothing was held. Try again in a moment.",
      ...none,
    };
  }
  if (err.status === 403 && err.code === "not_admitted") {
    return {
      kind: "not_admitted",
      message: "You need to wait in the queue before choosing seats.",
      ...none,
    };
  }
  if (err.status === 409 && err.code === "hold_limit_exceeded") {
    return { kind: "limit", message: "You can hold up to 6 seats per booking.", ...none };
  }
  if (err.status === 409) {
    return {
      kind: "taken",
      message: "Someone else got there first.",
      seatIds: seatIdsFrom(err.details),
      retryAfterSeconds: null,
    };
  }
  if (err.status === 410) {
    return {
      kind: "expired",
      message: "Your 5-minute hold ended, so the seats went back on sale.",
      ...none,
    };
  }
  if (err.status === 429) {
    const s = err.retryAfterSeconds;
    return {
      kind: "rate_limited",
      message: s ? `Too many tries. Try again in ${s} s.` : "Too many tries. Try again shortly.",
      seatIds: [],
      retryAfterSeconds: s,
    };
  }
  return { kind: "other", message: err.message, ...none };
}
