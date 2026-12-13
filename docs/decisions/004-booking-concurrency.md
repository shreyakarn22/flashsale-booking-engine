# 004: Booking concurrency (DRAFT, rewrite in your own words)

## Context
Many users can try to book the same seat at the same moment. The spec requires 0 double bookings. We want to compare two locking strategies, and keep the database as the final judge either way.

## Decision
1. **Two strategies behind one setting.** `BOOKING_LOCK_STRATEGY` (`pessimistic` default, or `optimistic`), overridable per call with `strategy=`. Pessimistic: `SELECT ... FOR UPDATE` on the seats, then check bookings, then insert. Optimistic: read seat versions with no lock, check bookings, bump each version with `UPDATE ... WHERE version = seen`, then insert. A bump that changes 0 rows means someone else got there first; there is no retry.
2. **The work runs inside a SAVEPOINT** (`db.begin_nested()`). If booking fails, only the savepoint rolls back, so the caller's transaction is still usable and can report the error or continue.
3. **The unique constraint is the final guard.** `uq_bookings_show_id_seat_id` stops a double booking even if the locking logic is wrong. A unique violation (SQLSTATE 23505) on exactly that constraint is turned into `SeatAlreadyBooked`; any other integrity error is re-raised.
4. **The service never commits.** The caller owns the transaction, so slice 7 can book, consume the hold and write the outbox row in one transaction.
5. **Optimistic reads versions before checking bookings.** The version we compare against is then never newer than the bookings we looked at, so a booking made in between shows up as a version change.
6. **Seat ids are de-duplicated and sorted.** Every transaction then locks and bumps seats in the same order, so two requests cannot wait on each other in a circle. Drill C showed that shuffled order deadlocks the optimistic path.

## Alternatives
- One strategy only: rejected. The project wants a measured comparison of the two, and a setting keeps the switch cheap.
- Retry on an optimistic conflict: not done. The caller gets `SeatAlreadyBooked`; retries can be added if load tests show a need.
- Commit inside the service: rejected. It would make the later single-transaction booking (book + consume hold + outbox) impossible.
- Rely on the unique constraint alone: rejected. It is the last guard, but the locks give clean errors earlier and avoid wasted work.

## Consequences
- Break-it drills (see docs/notes/4b-explain.md) show the tests do not prove everything: the 100-user pessimistic test is timing-dependent, the SAVEPOINT is guarded by one test only, and the shuffled-order deadlock does not appear on every seed or run. k6 is the real proof.
- `uq_seats_show_id_id` does nothing for `lock_seats` (the primary key serves it), but the composite foreign key from bookings needs it. Keep it.
- EXPLAIN on about 100k seats and 50k bookings showed no Seq Scan on a real table for the three measured queries.
