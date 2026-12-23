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
- Week 1 slice 5: HTTP endpoints. 5a: GET /shows (one query, seats_total and seats_available), GET /shows/{id}/seats (status available | booked; held comes with Redis), GET /bookings/{id}. 5b: POST /bookings (body show_id, seat_ids 1 to 6 unique, user_id; header Idempotency-Key required). The route owns the transaction; 201, 409 with seat ids, 404, 422. Idempotency in a new table `idempotency_keys` (migration b3f8a2c6d914, model app/models/idempotency_key.py): insert-first guard keyed by (user_id, key), response stored as exact text and replayed byte-identical, only successes stored. 163 tests pass, ruff clean. 100 concurrent POSTs for one seat give 1x201 and 99x409 for both strategies with a warmed pool; same key 10 and 100 times at once gives one booking. Draft decision record: docs/decisions/005. Break-it drills run (see the report).
- Week 1 Block B (slices 6, 6b, 6c): Redis layer. 6: POST /holds (one Lua script, all or none, per-user limit of 6, one expiry computed from Redis TIME, Idempotency-Key replay), DELETE /holds/{token} (compare-and-delete, always 204), seat map marks `held` with one MGET and returns `{holds_known, seats}` (breaking change to the response shape), POST /bookings takes an optional `hold_token` (410 hold_expired, 403 hold_mismatch, hold consumed after the commit) and the direct path refuses held seats (409 seat_held). 6b: waiting room (zset per show, counter score, POST /shows/{id}/queue, GET /shows/{id}/queue/{user_id}, `admit_next`, admitter task in the app lifespan with a Redis lock, WAITING_ROOM_REQUIRED). 6c: Lua token bucket as a FastAPI dependency on POST /holds, POST /bookings and the queue join (429 + Retry-After, fails open). Tests use a Redis 7 testcontainer with FLUSHDB per test. All tests pass, ruff clean. Draft decision record: docs/decisions/006. Break-it drills run (see the report). No dependency was added.
- Block C0: matches and stadium seating. Migration `c5d2e8f1a370` (venues city + layout_key; shows teams, sale_opens_at, waiting_room_enabled; seats block_code, stand_name, level, row_label, seat_number, view_score, restricted_view, UNIQUE per position). `app/services/catalog.py` (booking fee, view score, show status as pure functions). Seed rewritten (`seed_matches`): 3 venues, 6 matches, 500 seats each in 12 blocks x 5 rows. API: GET /shows with city and date filters and the new fields, GET /shows/{id} with blocks, richer seat map, GET /shows/{id}/queue/stats. `BOOKING_FEE_BPS` setting. Waiting room required by the global setting or the show's flag. Draft decision record: docs/decisions/007. Hypothesis added as a dev dependency. 325 tests pass, ruff clean, break-it drills run (see the report). `docs/frontend/openapi.json` regenerated.
- Block C1: payment, signed webhook, outbox. Migration `d7a1f3c9b240` (payment_attempts, processed_webhook_events, payment states awaiting_retry and needs_refund, lookup indexes). POST /payments (server-computed amount, idempotent, retry adds an attempt, rate limited per hold owner), GET /payments/{id}, POST /webhooks/payments (HMAC, 5 min tolerance, replay and duplicate safe, books and writes the outbox in one transaction), dev-only mock gateway, GET /bookings/{id} returns the whole order with a QR payload. 387 tests pass, ruff clean, three break-it drills matched their predictions. No dependency added. Draft decision record: docs/decisions/008. `docs/frontend/openapi.json` regenerated.
- Block C2: Celery worker + Beat (admitter, outbox publisher, hold expiry, payment sweeper, idempotency key cleanup), live seat updates over SSE, `admitted_until` on queue status, `layout_key` on shows. Migration `f3b8d1c6a925` (outbox retry columns, `needs_refund` attempt status). A late success webhook is now applied, and a second success marks that attempt `needs_refund`. Dependency added: celery[redis]. 431 tests pass, ruff clean, three break-it drills matched. Draft decision record: docs/decisions/009. `docs/frontend/openapi.json` regenerated.
- Block C3: load test tooling. `python -m app.bench reset|verify` (a separate benchmark show), `k6/flash_sale_1k.js` (1,000 users; 500 seats x 2, or hot seats 50 x 20), docs/benchmarks/README.md with run steps and an empty results table. Trial runs showed errors under the burst (item 22); no results recorded yet. Draft decision record: docs/decisions/011. No Python dependency added.
## Running locally
All commands are PowerShell, run from the project folder. Use one VS Code terminal for each of the last three.

First, once per session:
```powershell
docker compose up -d
uv run alembic upgrade head
```
Terminal 1, the API (the timeout stops open live streams from blocking Ctrl+C):
```powershell
uv run uvicorn app.main:create_app --factory --port 8000 --timeout-graceful-shutdown 5
```
Terminal 2, the Celery worker (`--pool=solo` is required on Windows):
```powershell
uv run celery -A app.workers.celery_app worker --pool=solo --loglevel=info
```
Terminal 3, Celery Beat:
```powershell
uv run celery -A app.workers.celery_app beat --loglevel=info
```
Expected: the worker prints `ready.`; Beat prints `beat: Starting...`; the worker then logs `Task admit ... succeeded` about once a second.

**The waiting room admits nobody unless Beat AND the worker are running.** Live `booked` updates, hold expiry, the payment timeout and key cleanup need both too. Restart the worker and Beat after changing code or `.env`. Stop each with Ctrl+C.
## Current slice
- Block C3: run the four rows in docs/benchmarks/README.md and fill in the results
- Block C2: apply the migration to the dev database, try the three processes, then commit
- Block C1, C0 and B: confirm the dev database steps and that CI is green
## Next
- Tune for the burst (item 22), then rerun the load test
- Live updates in the frontend (the API side is ready)
## Open questions
1. POST /bookings still books without payment (kept for the k6 benchmark). Remove or restrict it before any real deployment.
2. Answered in C1: the client polls GET /payments/{id} (SSE later).
3. Answered in C2: Redis TTL ends a hold; a Beat task publishes the freed seats. The Postgres `holds` rows of expired holds still say `active`.
4. Cancellation (week 4) must free the seat. bookings has UNIQUE (show_id, seat_id) and status `confirmed` only, so a cancelled booking would still block the seat. Options: a partial unique index `WHERE status = 'confirmed'` (then add `cancelled` to the status CHECK), or move cancelled rows to a history table.
5. shows.venue_id and holds.show_id have no indexes yet. Add them when a query needs them.
6. The seed finds the venue and show by name, and neither has a UNIQUE constraint. Two seed runs at the same moment could create duplicates (seats are safe: UNIQUE show_id + seat_no). Fine for a one-person CLI; revisit if seeding ever runs from CI or deploy scripts.
7. The 100-user pessimistic test is timing-dependent (the connection pool starts cold, so the race is not forced). Optional fix: pre-open the pool connections before the barrier. k6 is the real proof.
8. Answered in C2: POST /bookings keys are deleted after 24 h.
9. The browser frontend (week 2, Next.js) will call this API from another origin, so the API will need CORS.
10. Rate limiting by body `user_id` can be spoofed (no auth). Follow-up: a per-IP bucket next to it.
11. A seat booked in Postgres between the hold's Postgres check and its Redis script can still get a hold. Booking it then fails on the unique constraint; the hold runs out by TTL.
12. docs/spec.md still says DELETE /holds gives 404/403 and POST /holds gives 429 for the hold limit. The code gives 204 always and 409 hold_limit_exceeded. Update the spec table when the constraints allow.
13. One test run hung once for over 10 minutes and did not repeat on three later full runs. Cause not found. If it returns, run `uv run pytest -v -x` to see which test it stops on.
14. Answered in C2: the admitter runs from Celery Beat.
15. `needs_refund` payments are only flagged. Who refunds, and when?
16. Answered in C2: the sweeper moves it to `awaiting_retry` after `PAYMENT_PENDING_TIMEOUT_SECONDS`.
17. processed_webhook_events rows are never deleted (same TTL job as idempotency keys).
18. docs/spec.md still says a failed payment releases the hold; the code keeps it (decision 008).
19. Dead-lettered outbox rows and `needs_refund` attempts are only logged and flagged. Nobody is alerted.
20. Each open seat stream holds one Redis connection (up to `SSE_MAX_CONNECTIONS`). One shared subscription per API instance would scale further; decide after k6.
21. processed_webhook_events rows are still never deleted (item 17).
22. First load-test finding, untuned: under 1,000 simultaneous requests, many connections are refused (cause not proven) and Redis raises MaxConnectionsError (pool of 100). The database pool is 15. Tuning needs my OK.
## Deferred to end of week 1
- Day 1 quiz (5 questions); rewrite decision records 001, 002, 003, 004, 005, 006, 007, 008, 009 and 011 in my own words
