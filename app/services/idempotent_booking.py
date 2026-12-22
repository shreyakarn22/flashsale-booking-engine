"""POST /bookings with an Idempotency-Key: the same request never books twice.

Order matters. The key row is inserted FIRST, in the request's own
transaction, so the primary key decides who owns the key. The service never
commits: the route does. If booking fails the route rolls back and the key row
disappears with it, so failures are never stored.

The replay path relies on READ COMMITTED (Postgres default): after the insert
reports a conflict, the next statement takes a fresh snapshot and sees the
other transaction's committed row. Under REPEATABLE READ it would not.
"""

import hashlib
import json

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import HoldExpired, HoldMismatch, SeatHeld
from app.repositories import holds as holds_repo
from app.repositories import idempotency as repo
from app.repositories import outbox as outbox_repo
from app.schemas.bookings import BookedSeat, BookingsCreated
from app.services.booking import LockStrategy, book_seats


class IdempotencyKeyReused(Exception):
    """The same key (for this user) arrived with a different request body."""


def hash_request(
    show_id: int, seat_ids: list[int], user_id: str, hold_token: str | None = None
) -> str:
    """sha256 of the canonical request. Seat order does not matter.

    The token is part of the request only when given, so hashes stored before
    holds existed still match.
    """
    fields: dict = {
        "show_id": show_id,
        "seat_ids": sorted(seat_ids),
        "user_id": user_id,
    }
    if hold_token is not None:
        fields["hold_token"] = hold_token
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


async def book_idempotently(
    db: AsyncSession,
    redis: Redis,
    *,
    key: str,
    show_id: int,
    seat_ids: list[int],
    user_id: str,
    strategy: LockStrategy,
    hold_token: str | None = None,
) -> str:
    """Return the exact JSON text of the 201 response (new or replayed).

    Raises IdempotencyKeyReused, SeatAlreadyBooked, SeatNotFound, SeatHeld,
    HoldExpired or HoldMismatch; the caller must roll back on any of them.
    The hold is NOT consumed here: the caller does that after the commit.
    """
    request_hash = hash_request(show_id, seat_ids, user_id, hold_token)

    if not await repo.claim_key(db, user_id, key, request_hash):
        stored = await repo.get_key(db, user_id, key)
        if stored is None or stored.response_body is None:
            # Committed keys always carry a body. The cleanup task could delete a
            # day-old key right here; the client's next retry then books anew.
            raise RuntimeError("idempotency key exists but has no stored response")
        if stored.request_hash != request_hash:
            raise IdempotencyKeyReused(key)
        return stored.response_body

    # Only a fresh request is checked against Redis: a replay returns the stored
    # answer even though its hold is long gone.
    if hold_token is None:
        held = await holds_repo.held_seat_ids(redis, show_id, seat_ids)
        if held:
            raise SeatHeld(held)
    else:
        outcome = await holds_repo.verify(
            redis, token=hold_token, show_id=show_id, user_id=user_id, seat_ids=seat_ids
        )
        if outcome == "expired":
            raise HoldExpired(hold_token)
        if outcome == "mismatch":
            raise HoldMismatch(hold_token)

    rows = await book_seats(
        db, show_id=show_id, seat_ids=seat_ids, user_id=user_id, strategy=strategy
    )
    body = BookingsCreated(
        show_id=show_id,
        user_id=user_id,
        bookings=[BookedSeat(id=r.id, seat_id=r.seat_id) for r in rows],
    ).model_dump_json()
    # Same transaction as the bookings, so the live seat map hears of exactly
    # the bookings that were committed.
    await outbox_repo.add_event(
        db,
        aggregate="booking",
        event_type="booking.confirmed",
        payload={
            "payment_id": None,
            "booking_ids": [str(r.id) for r in rows],
            "show_id": show_id,
            "seat_ids": [r.seat_id for r in rows],
            "user_id": user_id,
        },
    )
    await repo.store_response(db, user_id, key, body)
    return body
