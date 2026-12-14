# 006 Redis holds, waiting room and rate limiter (DRAFT)

> DRAFT written by Claude. Rewrite it in your own words.

## Context
Seats must be held for a few minutes while a user pays, with no two users holding the same seat. Decision 003 made Redis the source of truth for holds and Postgres the last guard. The waiting room and the rate limiter share the same Redis tooling.

## Decision
- **Key layout.** One key per held seat (`hold:{show}:seat:{seat}` = token), one hash per token (show, user, seats), one sorted set per user and show (member = seat, score = expiry in ms). Every key of a hold gets the same expiry, computed once inside the script from Redis `TIME`, and the user set gets a `PEXPIREAT` so it never leaks.
- **One Lua script per write.** `hold` checks every seat, the per-user limit and the idempotency key, then sets everything, or sets nothing. A script runs alone, so nothing can interleave. `release` deletes a seat key only while it still holds that token (compare-and-delete). `check_hold` is a read-only check used by booking.
- **Booking.** The token is optional. With a token the seat set must equal the hold's seats exactly (a hold is one unit). The check runs after the idempotency key is claimed, so a replay still returns the stored 201. The hold is consumed after `commit`; if Redis fails then, the booking stands and the hold expires by TTL. Without a token the booking checks Redis with one MGET and refuses held seats (409 `seat_held`); that path stays for the k6 locking benchmark.
- **DELETE /holds/{token}** always returns 204. The token is the capability and compare-and-delete makes a wrong token harmless.
- **Seat map.** One MGET. If Redis fails the map still loads, with `holds_known: false`, and held seats then show as available.
- **Waiting room.** A sorted set per show whose score is a counter from `INCR` inside the join script, so order is arrival order even within one millisecond. `admit_next` pops the n earliest and sets a TTL key per admitted user. The admitter is an asyncio task in the app lifespan; each tick takes a Redis lock (`SET NX PX` about 900 ms), so several processes cannot admit more than the configured rate.
- **Rate limiter.** A Lua token bucket per (endpoint, user_id) using Redis `TIME`. 429 with `Retry-After`. It fails open when Redis errors.

## Alternatives not chosen
- A hash per show or a sorted set by expiry for holds: no per-field TTL, so a sweep job would be needed.
- A Python loop of per-seat `SET NX`: not atomic. A failed attempt leaves earlier seats held, and two limit checks can both pass (shown by the break-it drills).
- Consuming the hold before the commit: a failed commit would lose the user's hold.
- Celery Beat for the admitter now: needs a new dependency and a worker; next block.
- Fixed-window or sliding-window-log rate limiting: a burst at the window edge, or memory per request.

## Known gaps
- **Rate limiting by body `user_id` can be spoofed**, because there is no authentication. The follow-up is a per-IP bucket next to it.
- A seat booked in Postgres between the Postgres check and the Redis script can get a hold; booking then fails on the unique constraint.
- The scripts build seat key names themselves, which is fine on one Redis node but would need hash tags on a cluster.
- docs/spec.md differs from the code: DELETE /holds gives 204 always (spec: 404/403), and the hold limit gives 409 `hold_limit_exceeded` (spec: 429).
- Redis has no volume (decision 001), so a Redis restart loses all holds. Postgres still prevents double booking.

## Consequences
- The seat map response changed from a list to `{holds_known, seats}`.
- Tests need Docker for Redis as well as Postgres.
