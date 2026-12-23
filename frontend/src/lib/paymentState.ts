import type { AttemptOut, PaymentOut } from "@/api/types";

// What the pay screen shows, worked out from the payment the server reports.
export type PayUiState =
  | "idle" // no payment started yet
  | "processing" // created / pending: keep polling, never send a second charge
  | "retry" // awaiting_retry: the attempt failed, the hold is still alive
  | "needs_refund" // someone else got the seat; the server will refund
  | "succeeded"
  | "failed"; // final failure: nothing more to retry

export interface PayView {
  state: PayUiState;
  keepPolling: boolean;
}

export function mapPayment(p: PaymentOut | null | undefined): PayView {
  if (!p) return { state: "idle", keepPolling: false };
  switch (p.status) {
    case "created":
    case "pending":
      return { state: "processing", keepPolling: true };
    case "awaiting_retry":
      return { state: "retry", keepPolling: false };
    case "needs_refund":
      return { state: "needs_refund", keepPolling: false };
    case "succeeded":
      // The ticket page needs the booking id; wait for it if it is not there yet.
      return p.booking_id
        ? { state: "succeeded", keepPolling: false }
        : { state: "processing", keepPolling: true };
    case "failed":
      return { state: "failed", keepPolling: false };
  }
}

/** The newest attempt still waiting for the gateway, or null. */
export function latestPendingAttempt(p: PaymentOut): AttemptOut | null {
  const pending = p.attempts.filter((a) => a.status === "pending");
  if (pending.length === 0) return null;
  return pending.reduce((a, b) => (Date.parse(b.created_at) > Date.parse(a.created_at) ? b : a));
}
