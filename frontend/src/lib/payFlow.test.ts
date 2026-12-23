import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { createMockApis } from "@/api/mock";
import type { PaymentsApi } from "@/api/interfaces";
import { completePayment, openPayment, preparePayment } from "./payFlow";

function memoryStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() {
      return m.size;
    },
    clear: () => m.clear(),
    getItem: (k) => m.get(k) ?? null,
    key: (i) => [...m.keys()][i] ?? null,
    removeItem: (k) => void m.delete(k),
    setItem: (k, v) => void m.set(k, v),
  };
}

async function holdTwoSeats() {
  const apis = createMockApis();
  const { hold } = await apis.holds.create({ showId: 1, seatIds: [1, 2], userId: "u-test0001", idempotencyKey: "h1" });
  return { apis, hold };
}

describe("payment intent: prepare then complete", () => {
  let s: Storage;
  beforeEach(() => {
    s = memoryStorage();
  });

  it("prepare creates the payment and returns the server's amount, charging nothing", async () => {
    const { apis, hold } = await holdTwoSeats();
    const out = await preparePayment(apis.payments, hold.token, s);
    const p = await apis.payments.get(out.paymentId);
    expect(out.amountPaise).toBe(p.amount_paise);
    expect(p.status).toBe("pending");
    expect(p.attempts.every((a) => a.status === "pending")).toBe(true);
    expect(p.booking_id).toBeNull();
  });

  it("a refresh replays the same payment: same key, same payment, no extra attempt", async () => {
    const { apis, hold } = await holdTwoSeats();
    const create = vi.fn(apis.payments.create);
    const payments: PaymentsApi = { ...apis.payments, create };
    const first = await preparePayment(payments, hold.token, s);
    const again = await preparePayment(payments, hold.token, s);
    expect(again.paymentId).toBe(first.paymentId);
    expect(create.mock.calls[1][0]).toEqual(create.mock.calls[0][0]);
    expect((await apis.payments.get(first.paymentId)).attempts).toHaveLength(1);
  });

  it("complete (success) books the seats", async () => {
    const { apis, hold } = await holdTwoSeats();
    const { paymentId } = await preparePayment(apis.payments, hold.token, s);
    await completePayment(apis.payments, paymentId, false);
    const p = await apis.payments.get(paymentId);
    expect(p.status).toBe("succeeded");
    expect(p.booking_id).not.toBeNull();
  });

  it("fail, then a retry sends the SAME key and body and lands on the same payment", async () => {
    const { apis, hold } = await holdTwoSeats();
    const create = vi.fn(apis.payments.create);
    const payments: PaymentsApi = { ...apis.payments, create };

    const first = await preparePayment(payments, hold.token, s);
    await completePayment(payments, first.paymentId, true);
    expect((await apis.payments.get(first.paymentId)).status).toBe("awaiting_retry");

    const second = await preparePayment(payments, hold.token, s); // the Retry click
    expect(second.paymentId).toBe(first.paymentId);
    expect(create.mock.calls[1][0]).toEqual(create.mock.calls[0][0]);
    expect((await apis.payments.get(first.paymentId)).attempts).toHaveLength(2);

    await completePayment(payments, second.paymentId, false);
    expect((await apis.payments.get(first.paymentId)).status).toBe("succeeded");
  });

  it("complete with no pending attempt does nothing (a refresh after the click)", async () => {
    const { apis, hold } = await holdTwoSeats();
    const { paymentId } = await preparePayment(apis.payments, hold.token, s);
    await completePayment(apis.payments, paymentId, false);
    const mockComplete = vi.fn(apis.payments.mockComplete);
    await completePayment({ ...apis.payments, mockComplete }, paymentId, false);
    expect(mockComplete).not.toHaveBeenCalled();
  });

  it("a hold that ended is a 410 and nothing is created", async () => {
    const { apis } = await holdTwoSeats();
    await expect(preparePayment(apis.payments, "mock-hold-nope", s)).rejects.toMatchObject({ status: 410 });
  });

  it("sweeper case: an attempt failed while the page was open, so complete POSTs again (same key and body) before paying", async () => {
    const { apis, hold } = await holdTwoSeats();
    const create = vi.fn(apis.payments.create);
    const payments: PaymentsApi = { ...apis.payments, create };
    const { paymentId } = await preparePayment(payments, hold.token, s);
    // The backend sweeper fails the pending attempt after 120 s.
    const pending = (await apis.payments.get(paymentId)).attempts[0];
    await apis.payments.mockComplete(pending.id, "fail");
    expect((await apis.payments.get(paymentId)).status).toBe("awaiting_retry");

    await completePayment(payments, paymentId, false, hold.token, s);

    expect(create).toHaveBeenCalledTimes(2);
    expect(create.mock.calls[1][0]).toEqual(create.mock.calls[0][0]);
    const p = await apis.payments.get(paymentId);
    expect(p.attempts).toHaveLength(2);
    expect(p.status).toBe("succeeded");
  });

  it("complete does not POST again when the payment is still pending", async () => {
    const { apis, hold } = await holdTwoSeats();
    const create = vi.fn(apis.payments.create);
    const payments: PaymentsApi = { ...apis.payments, create };
    const { paymentId } = await preparePayment(payments, hold.token, s);
    await completePayment(payments, paymentId, false, hold.token, s);
    expect(create).toHaveBeenCalledTimes(1);
  });
});

describe("open: restore a payment after a refresh", () => {
  let s: Storage;
  beforeEach(() => {
    s = memoryStorage();
  });

  it("nothing stored: creates the payment (POST)", async () => {
    const { apis, hold } = await holdTwoSeats();
    const create = vi.fn(apis.payments.create);
    const out = await openPayment({ ...apis.payments, create }, hold.token, s);
    expect(create).toHaveBeenCalledTimes(1);
    expect(out.amountPaise).toBeGreaterThan(0);
  });

  it("a stored failed payment is read with GET: no POST, no extra attempt, the status is awaiting_retry", async () => {
    const { apis, hold } = await holdTwoSeats();
    const first = await preparePayment(apis.payments, hold.token, s);
    await completePayment(apis.payments, first.paymentId, true, hold.token, s);

    const create = vi.fn(apis.payments.create);
    const out = await openPayment({ ...apis.payments, create }, hold.token, s);

    expect(create).not.toHaveBeenCalled();
    expect(out.paymentId).toBe(first.paymentId);
    expect(out.amountPaise).toBe((await apis.payments.get(first.paymentId)).amount_paise);
    const p = await apis.payments.get(first.paymentId);
    expect(p.status).toBe("awaiting_retry");
    expect(p.attempts).toHaveLength(1);
  });

  it("a stored id the server does not know (404) falls back to the POST", async () => {
    const { apis, hold } = await holdTwoSeats();
    const first = await preparePayment(apis.payments, hold.token, s);
    s.setItem(`flashsale.payment.${hold.token}`, "00000000-gone");
    const create = vi.fn(apis.payments.create);
    const out = await openPayment({ ...apis.payments, create }, hold.token, s);
    expect(create).toHaveBeenCalledTimes(1);
    expect(out.paymentId).toBe(first.paymentId); // same key, same payment
  });

  it("another error from the GET (503) is thrown, not hidden by a POST", async () => {
    const { apis, hold } = await holdTwoSeats();
    await preparePayment(apis.payments, hold.token, s);
    const create = vi.fn(apis.payments.create);
    const get = vi.fn().mockRejectedValue(new ApiError("down", 503, "unavailable"));
    await expect(openPayment({ ...apis.payments, get, create }, hold.token, s)).rejects.toMatchObject({ status: 503 });
    expect(create).not.toHaveBeenCalled();
  });
});
