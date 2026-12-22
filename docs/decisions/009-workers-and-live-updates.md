# 009: Background workers and live seat updates (DRAFT)

> DRAFT written by Claude. Rewrite it in your own words.

## Context

The outbox (008) had no publisher, the admitter ran inside every API process, stuck payments and old idempotency keys stayed forever, and the seat map was polled.

## Decisions

1. **Celery with Redis as broker, run with `uv run`.** Beat schedules: admitter, outbox publisher and hold expiry every 1 s, payment sweeper every 10 s, key cleanup hourly. Old ticks expire instead of piling up. Each task runs the existing async code with `asyncio.run` and fresh connections.
2. **The outbox publisher is at-least-once.** It claims rows with `FOR UPDATE SKIP LOCKED`, publishes, and marks them in the same transaction. A crash in between sends the row again.
3. **Retries and dead letter are columns on `outbox`.** The delay doubles (at most 60 s); after 5 tries the row is dead-lettered. If Redis is unreachable the batch stops and no try is counted.
4. **Messages state what the seats are now** (`held`, `available`, `booked`), so duplicates are harmless. `booked` is final, which also covers messages out of order. Holds publish directly; bookings only through the outbox, so `POST /bookings` now writes an outbox row too.
5. **Expired holds are announced by a task.** A TTL sends no message, so each hold is noted in a sorted set (`holds:expiring`) and freed seats that are not booked or held again are published.
6. **SSE subscribes before reading the snapshot**, so no change falls in between. It sends heartbeats and ends when Redis drops; the client reconnects. Streams use their own Redis pool.
7. **A payment pending over 120 s (a setting) becomes `awaiting_retry`.**
8. **A success for a failed attempt is applied.** The money was taken: book if the seats are free, otherwise `needs_refund`. If another attempt had already succeeded, the late one is marked `needs_refund` (charged twice). **This changes 008**, which ignored it.

## Alternatives not chosen

- Compose services for worker and Beat: needs a Dockerfile and a rebuild on every change.
- Synchronous database code in the worker: a second copy of the queries and a new driver.
- A dead-letter table, or retry counters in Redis: more code, or lost on restart.
- "These seats changed" messages with a re-query: database reads on every instance for every change.
- Redis keyspace notifications for expiry: extra server config, and a missed one is never repeated.
- One shared subscription per instance: scales better, more code.
- Ignoring late successes, or only flagging them: the user pays and gets nothing.

## Known gaps

- Pub/sub stores nothing. A client that is not connected relies on the snapshot when it returns.
- Hold-expiry updates lag by up to about a second.
- Marking published is safe against crashes, but a long Redis publish keeps the rows locked.
- The solo pool runs one task at a time, so a slow task delays the admitter.
- Running without the worker and Beat: nobody is admitted and no `booked` update is sent.
- Dead-lettered rows and `needs_refund` attempts raise no alert. To resend a row, clear `dead_lettered_at` and `attempts`.
- Holds made before this block are not in `holds:expiring`.

## Break-it drills

Each ran on the one test file concerned, not the full suite.

| Drill | Failed tests | As predicted |
|---|---|---|
| Remove `SKIP LOCKED` | two publishers share the work | yes |
| Commit `published_at` before publishing | crash, Redis down, bad event, backoff, dead letter | yes |
| Read the SSE snapshot before subscribing | change during the snapshot | yes |
