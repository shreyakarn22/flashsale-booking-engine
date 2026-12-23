import { beforeEach, describe, expect, it } from "vitest";
import { clearPayment, paymentRequest, rememberPaymentId, rememberedPaymentId } from "./payRetry";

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

describe("payment retry", () => {
  let s: Storage;
  beforeEach(() => {
    s = memoryStorage();
  });

  it("a retry reuses the same key and the same body", () => {
    const first = paymentRequest("hold-abc", s);
    const retry = paymentRequest("hold-abc", s);
    expect(retry.idempotencyKey).toBe(first.idempotencyKey);
    expect(retry.body).toEqual(first.body);
    expect(first.body).toEqual({ hold_token: "hold-abc" });
  });

  it("a different hold gets a different key", () => {
    expect(paymentRequest("hold-1", s).idempotencyKey).not.toBe(paymentRequest("hold-2", s).idempotencyKey);
  });

  it("clearing after success starts a fresh key and forgets the payment id", () => {
    const first = paymentRequest("hold-abc", s);
    rememberPaymentId("hold-abc", "pay-1", s);
    expect(rememberedPaymentId("hold-abc", s)).toBe("pay-1");
    clearPayment("hold-abc", s);
    expect(rememberedPaymentId("hold-abc", s)).toBeNull();
    expect(paymentRequest("hold-abc", s).idempotencyKey).not.toBe(first.idempotencyKey);
  });
});
