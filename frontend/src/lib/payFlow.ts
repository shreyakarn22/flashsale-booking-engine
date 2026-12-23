import { ApiError } from "@/api/client";
import type { PaymentsApi } from "@/api/interfaces";
import { latestPendingAttempt } from "./paymentState";
import { paymentRequest, rememberedPaymentId, rememberPaymentId } from "./payRetry";

export interface PaymentPrepared {
  paymentId: string;
  /** The server's amount (amount_paise). The screen shows nothing else. */
  amountPaise: number;
}

/**
 * Payment intent. POST /payments with the hold's stored key and body:
 *  - when the page opens (nothing is charged yet, the amount comes back),
 *  - after a refresh (same key, so the same payment comes back),
 *  - on Retry after a failure (same key, so the backend adds an attempt).
 */
export async function preparePayment(
  payments: PaymentsApi,
  holdToken: string,
  storage?: Storage | null,
): Promise<PaymentPrepared> {
  const req = paymentRequest(holdToken, storage);
  const created = await payments.create({ holdToken, idempotencyKey: req.idempotencyKey });
  rememberPaymentId(holdToken, created.payment_id, storage);
  return { paymentId: created.payment_id, amountPaise: created.amount_paise };
}

/**
 * The pay page opens. If this hold already has a payment (a refresh), READ it
 * with GET: a POST would add an attempt after a failure and hide the failure
 * banner. Only when nothing is stored, or the server has never heard of the
 * stored id (404), is the payment created with the POST. Any other error
 * (503, offline) is thrown so the page can say so.
 */
export async function openPayment(
  payments: PaymentsApi,
  holdToken: string,
  storage?: Storage | null,
): Promise<PaymentPrepared> {
  const known = rememberedPaymentId(holdToken, storage);
  if (known) {
    try {
      const p = await payments.get(known);
      return { paymentId: p.payment_id, amountPaise: p.amount_paise };
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 404)) throw err;
    }
  }
  return preparePayment(payments, holdToken, storage);
}

/**
 * The Pay click: finish the attempt the gateway is waiting on, on the dev mock
 * gateway (fail for the demo box, otherwise success). The result arrives by
 * polling GET /payments/{id}.
 *
 * The page may have been open for minutes: the backend sweeper fails a pending
 * attempt after 120 s (payment awaiting_retry). So the payment is re-read first;
 * if it is awaiting_retry, POST again with the same key and body to get a new
 * attempt, then complete that one. If no attempt is pending (already finished,
 * e.g. after a refresh) there is nothing to do.
 */
export async function completePayment(
  payments: PaymentsApi,
  paymentId: string,
  demoFail: boolean,
  holdToken?: string,
  storage?: Storage | null,
): Promise<void> {
  let payment = await payments.get(paymentId);
  if (payment.status === "awaiting_retry" && holdToken) {
    await preparePayment(payments, holdToken, storage);
    payment = await payments.get(paymentId);
  }
  const attempt = latestPendingAttempt(payment);
  if (!attempt) return;
  await payments.mockComplete(attempt.id, demoFail ? "fail" : "success");
}
