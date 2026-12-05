# Spec: flash-sale booking engine

## Problem
10,000 users try to book 500 seats in the same second (IPL drop / Tatkal style). Zero double bookings, zero lost seats.

## Non-functional targets
- 0 double bookings and 0 lost seats under load (proved with k6).
- Hold expiry: 5 minutes. p95 for hold and confirm reported from real runs.
- Survives: worker crash mid-payment, Redis restart mid-sale (Postgres unique constraint is the last guard).

## Entities and states
Implemented in Alembic migration `e1451c4ffa2b` (decision record 003). Ids: BIGINT identity for venues, shows, seats and outbox; UUID for holds, bookings and payments. Money is BIGINT paise; every `*_at` column is `timestamptz` (UTC).
- venues (id, name)
- shows (id, venue_id, name, starts_at)
- seats (id, show_id, seat_no, tier, price_paise) with UNIQUE (show_id, seat_no) and UNIQUE (show_id, id); the second exists so bookings can reference it; price_paise >= 0
- holds (id, show_id, seat_ids BIGINT[], user_id, token UNIQUE, expires_at, status, created_at); status in active, consumed, released, expired; `user_id` is text with no foreign key (no users table yet); `seat_ids` has no foreign keys (Postgres cannot put one on array elements)
- bookings (id, show_id, seat_id, user_id, payment_id NULL, status, created_at) with UNIQUE (show_id, seat_id) and a composite foreign key (show_id, seat_id) -> seats (show_id, id); status is `confirmed` only for now; payment_id is NULL for Monday and Tuesday bookings
- payments (id, hold_id, amount_paise, status, idempotency_key UNIQUE, created_at); hold_id is a foreign key to holds and not unique (a failed payment can be retried); amount_paise >= 0
- outbox (id, aggregate, event_type, payload JSONB, created_at, published_at NULL until published)
- Seat: available -> held -> booked (held -> available on expiry/failure)
- Payment: created -> pending -> succeeded | failed

## Main flow
1. Hot sale: user enters waiting room (Redis sorted set, admits N/sec, shows live position).
2. User picks seats -> Redis Lua script holds all or none (SET NX + 5-min TTL, per-user limit) -> returns hold token.
3. Payment (weeks 1–2: simple mock gateway with idempotency keys + HMAC-signed webhooks; week 3+: pays through Project 2).
4. Webhook -> one DB transaction: insert bookings, mark hold consumed, write outbox event.
5. Celery publishes outbox events -> Redis pub/sub -> live seat map updates on every instance.

## Failure paths
- Payment fails or times out -> release hold.
- Duplicate webhook -> ignored (idempotent).
- Worker crash -> outbox republished.
- Redis restart -> DB unique constraint still blocks double booking.

## Proof (README)
- Locking benchmark: pessimistic (SELECT ... FOR UPDATE) vs optimistic (version column) vs Redis lock: conflicts, latency.
- k6: 1,000 then 10,000 virtual users vs 500 seats.
- Chaos: kill Celery worker mid-payment, restart Redis mid-sale.
- Grafana: holds/sec, conflict rate, queue length, payment success.

## Week 1 slices
1. Thu: design doc (this file + architecture diagram), uv project, ruff, pre-commit, Docker Compose (Postgres + Redis).
2. Fri: FastAPI skeleton (app factory, settings, logging, async DB session, health, error handlers), pytest async client, GitHub Actions CI.
3. Sat: schema + Alembic migrations, constraints, seed 1 show x 500 seats, availability query.
4. Sun: booking commit, pessimistic vs optimistic behind a flag; 100 concurrent requests -> exactly 1 booking; index + EXPLAIN before/after.
5. Mon: endpoints (list shows, seat map, create booking, get booking) with tests and OpenAPI.
6. Tue: Redis Lua multi-seat hold with TTL, per-user limit, hold token, release; booking checks the token.
7. Wed: mock payment (idempotency, signed webhooks, outbox, timeout releases hold); first k6 run; decision record #1.

## Week 2 (later)
Celery + Beat, WebSockets/SSE live seat map, Next.js + TypeScript frontend, waiting room, rate limiter, CI/CD, AWS deploy, 10k k6 + chaos, Grafana. Policy-RAG support agent in week 4.

## API (Week 1)
All timestamps are UTC and all money is integer paise. Paths are a proposal until the Monday slice.

| Method | Path | Purpose | Success | Main errors | Idempotency-Key |
|---|---|---|---|---|---|
| GET | `/health` | Liveness and readiness (checks Postgres and Redis) | 200 | 503 a dependency is down | No |
| GET | `/shows` | List shows | 200 | none | No |
| GET | `/shows/{show_id}/seats` | Seat map for a show (seat, tier, price, status) | 200 | 404 unknown show | No |
| POST | `/holds` | Hold one or more seats for 5 minutes, all or none; returns a hold token | 201 | 409 a seat is taken; 422 bad seat list; 429 per-user hold limit | Required |
| DELETE | `/holds/{token}` | Release a hold early | 204 | 404 unknown or expired hold; 403 token belongs to another user | Required |
| POST | `/bookings` | Confirm a booking for the seats in a hold | 201 | 409 seat already booked; 410 hold expired; 403 wrong hold token; 404 unknown hold | Required |
| GET | `/bookings/{booking_id}` | Fetch a booking and its status | 200 | 404 unknown booking | No |
| POST | `/payments` | Start a payment for a hold | 201 | 404 unknown hold; 410 hold expired; 409 payment already exists with different parameters | Required |
| POST | `/payments/webhook` | Gateway reports the payment result | 200 (a duplicate also returns 200) | 401 bad HMAC signature; 422 bad payload | No (see below) |

Notes:
- A retry with the same Idempotency-Key and the same body returns the original response. The same key with a different body returns 422.
- The webhook is the one write without an Idempotency-Key. The gateway calls it, not our client. It is authenticated by an HMAC signature and deduplicated by the gateway's event id, which matches "duplicate webhook -> ignored" in the main flow.

### Assumptions and open questions
Assumptions (my proposal, not yet decided):
- The exact paths, and the 403, 410, 429 and 503 codes, are proposals to be confirmed when each endpoint is built.

Open questions for Wednesday (not decisions):
1. How `POST /bookings` relates to the payment webhook. The main flow says the webhook inserts the bookings. Proposed path: on Monday and Tuesday `POST /bookings` commits directly with no payment, so the endpoint, the hold-token check and the UNIQUE constraint can be built and tested. From Wednesday, bookings are created only by the webhook transaction. `POST /bookings` would then be removed, or would only validate the hold and start the payment. No new endpoint is added for this.
2. How the client learns the payment result. The client has no way to hear the webhook directly. Options: poll `GET /bookings/{booking_id}` until it exists, with a "no booking yet" answer meaning the payment is pending or failed; or add a payment status endpoint such as `GET /payments/{id}`. The second option adds an endpoint, so it is not in the table above. Week 2 SSE/WebSockets could replace polling.

## Targets
These are targets, not results. Nothing in this section has been measured.

| Target | Value |
|---|---|
| p95 latency, create hold | <= 300 ms |
| p95 latency, confirm booking | <= 500 ms |
| Load | 1,000 concurrent virtual users, on my laptop, everything in Docker |
| Double bookings | 0 |
| Lost seats | 0 |
| Hold TTL | 5 minutes |

Real numbers replace these after the first k6 run on Wednesday. Until then, nothing here may be quoted as a result. This section sits alongside "Non-functional targets" above and does not replace it.
