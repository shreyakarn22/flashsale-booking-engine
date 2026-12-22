# 008: Payments, signed webhook and outbox (DRAFT)

> DRAFT written by Claude. Rewrite it in your own words.

## Context

A user holds seats, pays, and gets a booking. Payment results arrive from a gateway by webhook, which can come twice, late, never, or from an attacker. A user must never be charged twice and a seat must never be sold twice.

## Decisions

1. **One payment per hold, many attempts.** `payments` plus `payment_attempts`. A retry after a failure adds an attempt to the same payment. Partial unique indexes allow one `pending` and one `succeeded` attempt per payment. The attempt id is the gateway session id, so a result says which try it is about.
2. **The hold is written to Postgres when payment starts.** Redis stays the source of truth for holds (006). `POST /payments` copies the hold into `holds`, locks that row, then creates or reuses the payment. Lock order everywhere: hold, payment, seats.
3. **The server computes the amount**: sum of price plus booking fee per held seat, frozen when the payment is created.
4. **Idempotency.** `payments.idempotency_key` is unique. Same key and hold: the same payment, and a new attempt only if the last one failed. Same key, other hold: 422. Other key, same hold: 409 `payment_exists`. The key is looked up *before* the holds row; the other order let a twin request answer 422 (found by a concurrency test that failed once, then reproduced deliberately).
5. **Webhook trust.** HMAC-SHA256 over `timestamp.body`, constant-time compare, 5 minutes tolerance in both directions. No default secret: unset means 503.
6. **Applying a result once.** In one transaction: store the event id (a repeat is `duplicate`), lock hold and payment, and act only if the attempt is still `pending` (otherwise `ignored`). Bookings, payment state, hold state and the outbox row commit together or not at all. The Redis hold is released after the commit.
7. **Hold ran out before the result.** Free seats are booked anyway: the user paid. If a seat is booked, or held by another token, the payment becomes `needs_refund` and nothing is booked. If Redis cannot be read, book: the UNIQUE constraint still guards.
8. **Failed payment keeps the hold.** The payment becomes `awaiting_retry` and the 5 minute timer keeps running. **This is an intended change from docs/spec.md**, which says "Payment fails or times out -> release hold". The hold still ends by its TTL, so a timeout frees the seats.
9. **Outbox only.** The row is written now; Block C2 adds the publisher.
10. **Mock gateway** is registered only when `MOCK_GATEWAY_ENABLED=true`. It posts to `MOCK_GATEWAY_WEBHOOK_URL` with the standard library in a thread. A failed delivery is logged and returns 502.
11. **The order is the payment.** There is no `orders` table: the bookings sharing a `payment_id` are the order, and its ticket id (QR payload) is the booking of the lowest seat id.

## Alternatives not chosen

- An attempt counter on `payments`: loses history, and a late result cannot say which try it means.
- A new payment per retry: two of them could both succeed.
- `UNIQUE (hold_id)` on payments: the schema deliberately allows several (003); the hold row lock enforces the rule instead.
- `POST /payments/{id}/retry`: a second endpoint the frontend spec does not expect.
- A dev default webhook secret: anyone could forge a success if it were deployed.
- An `orders` table: cleaner, but more migration and code for the same answers today.
- httpx for the mock gateway: it is only a dev dependency.

## Differences from docs/spec.md

- Failed payment keeps the hold (decision 8).
- The path is `POST /webhooks/payments`, not `/payments/webhook`.
- `GET /payments/{id}` was added (spec open question 2). Payment states gained `awaiting_retry` and `needs_refund`.

## Known gaps

- No authentication: payment ids, booking ids and hold tokens are the capability.
- `POST /bookings` still books without paying (kept for the k6 locking benchmark).
- `needs_refund` is only flagged; nothing refunds.
- A success for an attempt already marked failed is ignored. The mock gateway cannot produce that; a real one would need a refund path.
- A payment whose result never arrives stays `pending`, and cannot be retried.
- The webhook body carries no amount, so the amount charged is not cross-checked.

## Break-it drills

| Drill | Failed tests | As predicted |
|---|---|---|
| Remove the timestamp tolerance check | old replay, future timestamp | yes |
| Remove the "attempt still pending" guard | second event about a finished attempt (both) | yes |
| Commit before the outbox write | outbox write fails | yes |
