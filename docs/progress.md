# Progress
## Done
- Repo created, memory files added
- Scaffold + local services: uv project (Python 3.12), ruff, pre-commit, Docker Compose (Postgres 16 + Redis 7, both healthy)
- Week 1 slice 1b: design doc. API table and Targets in docs/spec.md; docs/architecture.md with component diagram, happy-path sequence and guarantees table. Committed and pushed.
- Week 1 slice 2 (app part): FastAPI skeleton. App factory with lifespan-owned engine/Redis, typed settings from .env, JSON logs with a validated X-Request-ID, async session dependency, /health (Postgres + Redis), JSON error handlers. 19 tests pass, ruff clean, live /health checked against compose (200; 503 naming redis when Redis stopped), /docs loads. Committed and pushed. Draft decision record: docs/decisions/002.
- Week 1 slice 2b: GitHub Actions CI written. .github/workflows/ci.yml with parallel lint and test jobs, uv sync --locked, permissions contents: read, no service containers yet. Pinned actions/checkout@v7 and astral-sh/setup-uv@v10.4.2. Verified locally that all 19 tests pass without .env. README badge added.
## Current slice
- Week 1 slice 2b: commit, push and confirm a green run in the Actions tab, then slice 2 is closed
## Next
- Week 1 slice 3: schema + Alembic migrations
## Open questions
1. How POST /bookings relates to the payment webhook (direct commit Mon-Tue, webhook-only from Wed?)
2. How the client learns the payment result (poll GET /bookings/{id} or add GET /payments/{id})
3. What clears expired holds in Postgres (assumed: Celery Beat sweep)
## Deferred to end of week 1
- Day 1 quiz (5 questions); rewrite decision records 001 and 002 in my own words
