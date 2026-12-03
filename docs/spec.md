# Spec: flash-sale booking engine

## Problem
10,000 users try to book 500 seats in the same second (IPL drop / Tatkal style). Zero double bookings, zero lost seats.

## Non-functional targets
- 0 double bookings and 0 lost seats under load (proved with k6).
- Hold expiry: 5 minutes. p95 for hold and confirm reported from real runs.
- Survives: worker crash mid-payment, Redis restart mid-sale (Postgres unique constraint is the last guard).

## Entities and states
- venues, shows, seats (show_id, seat_no, tier, price_paise)
- holds (id, show_id, seat_ids, user_id, token, expires_at, status)
- bookings (id, show_id, seat_id, user_id, payment_id, status) with UNIQUE (show_id, seat_id)
- payments (id, amount_paise, status, idempotency_key UNIQUE)
- outbox (id, aggregate, event_type, payload, created_at, published_at)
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
