# 009 - Frontend payment retry and lost-hold detection (draft)

Status: draft. Rewrite in your own words.

## Context
A payment can fail while the seats are still held. The user must be able to retry without being charged twice. The server also knows about a lost hold before the browser's countdown does (clock drift, release from another tab).

## Decision
- One payment per hold. The Idempotency-Key and the body `{hold_token}` are stored in sessionStorage under the hold token and reused on every retry. They are cleared only on success or when the hold is abandoned. The backend then adds an attempt under the same payment.
- The result is read by polling `GET /payments/{id}`, restarted on every click, never taken from the click's own response.
- A hold also counts as lost when a fresh seat map shows any of my seats as not `held` (only when `holds_known` is true, the map is newer than the hold, and no payment is running).

## Alternatives not taken
- A new key per click: a failed network response could charge twice.
- A hold-status endpoint: needs backend work; the seat map already carries the information.
- Creating the payment when the pay page opens (so the amount shows before the click): extra payments for users who never click; kept as an option.

## Consequences
- The amount is shown only after the first POST, from `amount_paise`.
- If the seat map is delayed, a lost hold is noticed up to 3 s late; the countdown still covers normal expiry.
