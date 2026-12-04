# Progress
## Done
- Repo created, memory files added
- Scaffold + local services: uv project (Python 3.12), ruff, pre-commit, Docker Compose (Postgres 16 + Redis 7, both healthy)
- Week 1 slice 1b: design doc. API table and Targets added to docs/spec.md, docs/architecture.md added (component diagram, happy-path sequence, guarantees). Pending your preview and commit.
- Week 1 slice 2 (app part): FastAPI skeleton. App factory with lifespan-owned engine/Redis, typed settings from .env, JSON logs with a validated X-Request-ID, async session dependency, /health (Postgres + Redis), JSON error handlers. 19 tests pass, ruff clean, live /health checked against compose (200; 503 naming redis when redis stopped), /docs loads. Draft: docs/decisions/002. Pending your review and commit.
## Current slice
- Week 1 slice 2b: GitHub Actions CI (next session)
## Next
- Week 1 slice 3: schema + Alembic migrations
## Open questions
- Wednesday: how POST /bookings relates to the payment webhook (direct commit Mon-Tue, webhook-only from Wed?)
- Wednesday: how the client learns the payment result (poll GET /bookings/{id}, or add GET /payments/{id})
- Hold auto-release: is a Beat sweep needed for the DB hold status, beyond the Redis TTL?
