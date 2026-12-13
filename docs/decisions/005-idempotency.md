# 005: Idempotency for POST /bookings (DRAFT, rewrite in your own words)

## Context
A client that times out will retry POST /bookings. A retry must not book twice, and it should get the original answer back. Two retries can also arrive at the same moment. There is no auth yet, so the user comes from the request body.

## Decision
1. **A table, written in the booking's own transaction.** `idempotency_keys(user_id, key, request_hash, response_body, created_at)` with PRIMARY KEY (user_id, key). The key is scoped per user, so two users may send the same key independently.
2. **The insert is the guard, and it goes first.** `INSERT ... ON CONFLICT DO NOTHING RETURNING`. A returned row means this request owns the key; then it books, stores the response and the route commits. No row means the key exists. If the other transaction has not finished, Postgres makes the insert wait for it.
3. **Replay.** After a conflict, a plain SELECT reads the row: same `request_hash` replays the stored response; a different hash is 422 (`idempotency_key_reused`). The hash covers show_id, the sorted seat ids and user_id, so seat order does not matter.
4. **READ COMMITTED is required.** The replay SELECT is a new statement after the conflict, so it takes a new snapshot and sees the other transaction's committed row. Under REPEATABLE READ the snapshot would be older than that commit and the row would not be visible. Postgres' default is READ COMMITTED and the app does not change it.
5. **Only successes are stored.** The route rolls back on any error, and the key row goes with it. A retry after a 409 or 404 runs again. A concurrent duplicate that waited on a failed owner then becomes the owner and runs itself.
6. **Byte-identical replay.** The 201 body is serialized once and stored as `text`, then sent verbatim. `jsonb` would reorder keys, so it is not used.
7. **The route owns the transaction;** the service still never commits (see 004).

## Alternatives
- Redis `SET NX` with a TTL: rejected. State is lost on restart, so a retry would get 409 instead of the original answer, and the key would not be in the same transaction as the booking.
- Accept the header and store nothing: rejected. It is not idempotent.
- Check, then insert: rejected. Two requests can both see "no key" and both book. The seat UNIQUE would still stop a double booking, but the loser would get 409 or 500 instead of the original response. Break-it drill 1 showed exactly that.
- Store the response in `jsonb`: rejected (see 6).

## Consequences
- Locks are taken in this order: key row, then seats. Different keys never wait on each other for the key row.
- Old keys are never deleted yet (TTL cleanup is an open question).
- Break-it drills: check-then-insert broke only the same-key-concurrent tests; removing the 409 mapping broke 6 tests (409 and the 100-user tests); dropping the per-user scope broke the two-users test and the stored-key count in the 100-user tests.
- The key row is not tied to a hold. When holds arrive (week 1, slice 7) the hold token will be part of the request and of the hash.
