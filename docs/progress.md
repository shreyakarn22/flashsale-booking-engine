# Progress
## Done
- Repo created, memory files added
- Scaffold + local services: uv project (Python 3.12), ruff, pre-commit, Docker Compose (Postgres 16 + Redis 7, both healthy)
- Week 1 slice 1b: design doc. API table and Targets in docs/spec.md; docs/architecture.md with component diagram, happy-path sequence and guarantees table. Committed and pushed.
- Week 1 slice 2 (app part): FastAPI skeleton. App factory with lifespan-owned engine/Redis, typed settings from .env, JSON logs with a validated X-Request-ID, async session dependency, /health (Postgres + Redis), JSON error handlers. 19 tests pass, ruff clean, live /health checked against compose (200; 503 naming redis when Redis stopped), /docs loads. Committed and pushed. Draft decision record: docs/decisions/002.
- Week 1 slice 2b: GitHub Actions CI written. .github/workflows/ci.yml with parallel lint and test jobs, uv sync --locked, permissions contents: read, no service containers yet. Pinned actions/checkout@v7 and astral-sh/setup-uv@v10.4.2. Verified locally that all 19 tests pass without .env. README badge added.
- Week 1 slice 3a: schema + Alembic. Async Alembic (alembic/, alembic.ini with no URL), models in app/models/ (7 tables, naming convention, BIGINT/timestamptz type map), one migration `e1451c4ffa2b`. Constraints proven by tests on a real Postgres 16 testcontainer: duplicate booking, duplicate payment key, negative price/amount, invalid status, seat from another show, payment for unknown hold, up/down/up round trip, models match migration. 47 tests pass, ruff clean, up/down/up checked on the compose database. Draft decision record: docs/decisions/003. Spec Entities section updated.
## Current slice
- Week 1 slice 3a: commit and push, confirm CI is green (the test job now needs Docker, which ubuntu-latest has)
## Next
- Week 1 slice 3b: seed 1 show x 500 seats, availability query
## Open questions
1. How POST /bookings relates to the payment webhook (direct commit Mon-Tue, webhook-only from Wed?)
2. How the client learns the payment result (poll GET /bookings/{id} or add GET /payments/{id})
3. What clears expired holds in Postgres (assumed: Celery Beat sweep)
4. Cancellation (week 4) must free the seat. bookings has UNIQUE (show_id, seat_id) and status `confirmed` only, so a cancelled booking would still block the seat. Options: a partial unique index `WHERE status = 'confirmed'` (then add `cancelled` to the status CHECK), or move cancelled rows to a history table.
5. Foreign key columns have no indexes yet (shows.venue_id, holds.show_id, payments.hold_id, bookings.payment_id). Add them when a query needs them.
## Deferred to end of week 1
- Day 1 quiz (5 questions); rewrite decision records 001, 002 and 003 in my own words
