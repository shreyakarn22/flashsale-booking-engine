import { clearIdempotencyKey, getIdempotencyKey } from "./identity";

// One payment per hold. The Idempotency-Key and the body belong to the hold
// token, so a retry after a failure repeats exactly the same request and the
// backend adds an attempt under the same payment. They are cleared only when
// the payment succeeds or the hold is abandoned.
const action = (holdToken: string) => `pay-${holdToken}`;
const idKey = (holdToken: string) => `flashsale.payment.${holdToken}`;

function store(): Storage | null {
  return typeof window === "undefined" ? null : window.sessionStorage;
}

export function paymentRequest(holdToken: string, s: Storage | null = store()) {
  return {
    idempotencyKey: getIdempotencyKey(action(holdToken), s),
    body: { hold_token: holdToken },
  };
}

/** Kept so a refresh can resume polling the same payment. */
export function rememberPaymentId(holdToken: string, paymentId: string, s: Storage | null = store()): void {
  s?.setItem(idKey(holdToken), paymentId);
}

export function rememberedPaymentId(holdToken: string, s: Storage | null = store()): string | null {
  return s?.getItem(idKey(holdToken)) ?? null;
}

export function clearPayment(holdToken: string, s: Storage | null = store()): void {
  clearIdempotencyKey(action(holdToken), s);
  s?.removeItem(idKey(holdToken));
}
