# Progress
## Done
- Repo created, memory files added
- Scaffold + local services: uv project (Python 3.12), ruff, pre-commit, Docker Compose (Postgres 16 + Redis 7, both healthy)
- Week 1 slice 1b: design doc. API table and Targets in docs/spec.md; docs/architecture.md with component diagram, happy-path sequence and guarantees table. Committed and pushed.
- Week 1 slice 2 (app part): FastAPI skeleton. App factory with lifespan-owned engine/Redis, typed settings from .env, JSON logs with a validated X-Request-ID, async session dependency, /health (Postgres + Redis), JSON error handlers. 19 tests pass, ruff clean, live /health checked against compose (200; 503 naming redis when Redis stopped), /docs loads. Committed and pushed. Draft decision record: docs/decisions/002.
- Week 1 slice 2b: GitHub Actions CI written. .github/workflows/ci.yml with parallel lint and test jobs, uv sync --locked, permissions contents: read, no service containers yet. Pinned actions/checkout@v7 and astral-sh/setup-uv@v10.4.2. Verified locally that all 19 tests pass without .env. README badge added.
- Week 1 slice 3a: schema + Alembic. Async Alembic (alembic/, alembic.ini with no URL), models in app/models/ (7 tables, naming convention, BIGINT/timestamptz type map), one migration `e1451c4ffa2b`. Constraints proven by tests on a real Postgres 16 testcontainer: duplicate booking, duplicate payment key, negative price/amount, invalid status, seat from another show, payment for unknown hold, up/down/up round trip, models match migration. 47 tests pass, ruff clean, up/down/up checked on the compose database. Draft decision record: docs/decisions/003. Spec Entities section updated.CI green.
- Week 1 slice 3b: seed + availability query. `uv run python -m app.seed` (app/seed.py) creates 1 venue ("Wankhede Stadium"), 1 show ("IPL final", starts 30 days after first run) and 500 seats (A1..J50; A-B platinum 500000, C-F gold 250000, G-J silver 100000 paise, made-up demo prices) in one transaction; running it again changes nothing. `list_seat_availability(db, show_id)` in app/repositories/seats.py LEFT JOINs seats to bookings on show_id and seat_id and returns frozen `SeatAvailability` rows in id order. 19 new tests on the real Postgres container (seed counts, idempotency, tiers, availability, show scoping); 66 tests pass, ruff clean. Ran the CLI twice on the compose database: 1 / 1 / 500 both times.
- Week 1 slice 4a: `book_seats` service (app/services/booking.py) and SQL in app/repositories/bookings.py. Pessimistic (FOR UPDATE) and optimistic (seat version) strategies behind `BOOKING_LOCK_STRATEGY`, work inside a SAVEPOINT, unique violation mapped to `SeatAlreadyBooked`, service never commits. Draft decision record: docs/decisions/004.
- Week 1 slice 4b: EXPLAIN (ANALYZE, BUFFERS) on about 100k seats and 50k bookings in a scratch database (now dropped). Notes in docs/notes/4b-explain.md, raw output in docs/notes/4b-explain-raw.md, scripts in scripts/. Acceptance 4: no Seq Scan on a real table that an index would fix, so no migration. Dev database still has 500 seats. 101 tests pass, ruff check and format clean.
## Current slice
- Week 1 slice 4b: commit and push, confirm CI is green
## Next
- Week 1 slice 5
## Open questions
1. How POST /bookings relates to the payment webhook (direct commit Mon-Tue, webhook-only from Wed?)
2. How the client learns the payment result (poll GET /bookings/{id} or add GET /payments/{id})
3. What clears expired holds in Postgres (assumed: Celery Beat sweep)
4. Cancellation (week 4) must free the seat. bookings has UNIQUE (show_id, seat_id) and status `confirmed` only, so a cancelled booking would still block the seat. Options: a partial unique index `WHERE status = 'confirmed'` (then add `cancelled` to the status CHECK), or move cancelled rows to a history table.
5. Foreign key columns have no indexes yet (shows.venue_id, holds.show_id, payments.hold_id, bookings.payment_id). Add them when a query needs them.
6. The seed finds the venue and show by name, and neither has a UNIQUE constraint. Two seed runs at the same moment could create duplicates (seats are safe: UNIQUE show_id + seat_no). Fine for a one-person CLI; revisit if seeding ever runs from CI or deploy scripts.
7. The 100-user pessimistic test is timing-dependent (the connection pool starts cold, so the race is not forced). Optional fix: pre-open the pool connections before the barrier. k6 is the real proof.
## Deferred to end of week 1
- Day 1 quiz (5 questions); rewrite decision records 001, 002 and 003 in my own words
