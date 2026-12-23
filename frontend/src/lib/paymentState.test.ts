import { describe, expect, it } from "vitest";
import type { PaymentOut } from "@/api/types";
import { latestPendingAttempt, mapPayment } from "./paymentState";

const base: PaymentOut = {
  payment_id: "p1",
  status: "pending",
  amount_paise: 250000,
  show_id: 1,
  seat_ids: [1, 2],
  hold_expires_at: "2026-12-23T10:00:00Z",
  attempts: [],
  booking_id: null,
};
const withStatus = (status: PaymentOut["status"], booking_id: string | null = null): PaymentOut => ({
  ...base,
  status,
  booking_id,
});

describe("mapPayment", () => {
  it("no payment yet is idle and not polling", () => {
    expect(mapPayment(null)).toEqual({ state: "idle", keepPolling: false });
  });
  it("created and pending keep polling as processing", () => {
    expect(mapPayment(withStatus("created"))).toEqual({ state: "processing", keepPolling: true });
    expect(mapPayment(withStatus("pending"))).toEqual({ state: "processing", keepPolling: true });
  });
  it("awaiting_retry stops polling and offers a retry", () => {
    expect(mapPayment(withStatus("awaiting_retry"))).toEqual({ state: "retry", keepPolling: false });
  });
  it("needs_refund stops polling", () => {
    expect(mapPayment(withStatus("needs_refund"))).toEqual({ state: "needs_refund", keepPolling: false });
  });
  it("succeeded with a booking id is done", () => {
    expect(mapPayment(withStatus("succeeded", "b1"))).toEqual({ state: "succeeded", keepPolling: false });
  });
  it("succeeded without a booking id yet keeps polling", () => {
    expect(mapPayment(withStatus("succeeded"))).toEqual({ state: "processing", keepPolling: true });
  });
  it("failed is final: stop polling, no retry", () => {
    expect(mapPayment(withStatus("failed"))).toEqual({ state: "failed", keepPolling: false });
  });
});

describe("latestPendingAttempt", () => {
  const at = (id: string, status: "pending" | "failed", created: string) => ({
    id,
    status,
    created_at: created,
    finished_at: null,
  });
  it("picks the newest pending attempt", () => {
    const p = {
      ...base,
      attempts: [
        at("a1", "failed", "2026-12-23T10:00:00Z"),
        at("a2", "pending", "2026-12-23T10:01:00Z"),
        at("a0", "pending", "2026-12-23T09:59:00Z"),
      ],
    };
    expect(latestPendingAttempt(p)?.id).toBe("a2");
  });
  it("is null when nothing is pending", () => {
    expect(latestPendingAttempt({ ...base, attempts: [at("a1", "failed", "2026-12-23T10:00:00Z")] })).toBeNull();
  });
});
