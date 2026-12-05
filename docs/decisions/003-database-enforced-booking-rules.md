# 003: Booking rules enforced by the database (DRAFT, rewrite in your own words)

## Context
The spec says "0 double bookings and 0 lost seats", and that after a Redis restart "the Postgres unique constraint is the last guard". So the rules cannot live only in Python or Redis. They must be constraints in Postgres, and tests must prove it on a real Postgres.

## Decision
- **Rules are constraints, created by one Alembic migration.** UNIQUE (show_id, seat_no) and UNIQUE (show_id, id) on seats; UNIQUE (show_id, seat_id) on bookings; UNIQUE idempotency_key on payments; UNIQUE token on holds; CHECKs for non-negative paise and for allowed status values; foreign keys everywhere a row points at another.
- **A booking's seat belongs to its show** through a composite foreign key `bookings (show_id, seat_id) -> seats (show_id, id)`. A foreign key needs a unique target, so seats gets one extra `UNIQUE (show_id, id)` that the spec's list did not have. No separate foreign key on bookings.show_id: the composite one already guarantees the show exists.
- **Primary keys.** BIGINT identity for venues, shows, seats and outbox (internal, joined often, small indexes; outbox order matters). UUID (`gen_random_uuid()`) for holds, bookings and payments, because their ids appear in URLs and must not be guessable. The hold token is a separate unique column.
- **Types.** Money is BIGINT paise. Every timestamp is `timestamptz` (Postgres stores UTC). `Base.type_annotation_map` makes every `Mapped[int]` BIGINT and every `Mapped[datetime]` timestamptz, because SQLAlchemy would otherwise give INTEGER and a timestamp without time zone.
- **Status values are TEXT plus a named CHECK, not Postgres ENUM types.** Adding a value is a drop-and-recreate of one constraint, in a normal transaction. payments: created, pending, succeeded, failed. holds: active, consumed, released, expired. bookings: confirmed only (see open question in progress.md).
- **payments.hold_id** is NOT NULL with a foreign key to holds, and not unique, so a failed payment can be retried against the same hold. The webhook needs it to find the hold and its seats.
- **bookings.payment_id is nullable**, because Monday and Tuesday bookings commit without a payment (spec open question 1).
- **Constraint names come from a naming convention** in `app/models/base.py` (`uq_`, `ck_`, `fk_`, `pk_`, `ix_` plus table and columns). Tests match on those names, so a test cannot pass because of an unrelated error.
- **Tests run the real migration on a fresh Postgres 16 container** (testcontainers), not the compose database and not `create_all()`.

## Alternatives
- Check the rules in Python only: rejected. It races under load, and Redis can lose its state.
- A trigger for "seat belongs to show": rejected. Hidden logic that is harder to read and test than a composite foreign key.
- Postgres ENUM types for statuses: rejected. Changing them is awkward; a CHECK is one line.
- BIGINT or UUID for every table: rejected. BIGINT everywhere gives guessable ids in URLs; UUID everywhere makes the hot seats table and its indexes bigger for no benefit.
- A `hold_seats` join table instead of `holds.seat_ids`: not chosen, see below.

## Consequences
- **`holds.seat_ids` is a BIGINT[] and has a known weakness.** Postgres cannot put a foreign key on array elements, so a hold row can list a seat that does not exist or belongs to another show, and two holds can list the same seat. We accept it because Redis is the source of truth for holds (SET NX with a TTL) and the bookings constraints are the real guard: no hold can turn into a booking for a wrong or already-booked seat. If we ever need the database to enforce holds, switch to a `hold_seats` table.
- **`UNIQUE (show_id, seat_id)` on bookings blocks re-booking a cancelled seat**, which is why bookings.status only allows `confirmed` today.
- **Alembic autogenerate cannot see changes to CHECK constraints or server defaults**, so the `alembic check` test catches column and constraint drift but not those. Hand-review those in future migrations.
- Foreign key columns (shows.venue_id, holds.show_id, payments.hold_id, bookings.payment_id) have no index yet. Add them with the query that needs them.
- The constraint tests need Docker; CI runners have it.
