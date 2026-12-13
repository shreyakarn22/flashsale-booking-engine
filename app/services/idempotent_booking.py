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

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import idempotency as repo
from app.schemas.bookings import BookedSeat, BookingsCreated
from app.services.booking import LockStrategy, book_seats


class IdempotencyKeyReused(Exception):
    """The same key (for this user) arrived with a different request body."""


def hash_request(show_id: int, seat_ids: list[int], user_id: str) -> str:
    """sha256 of the canonical request. Seat order does not matter."""
    canonical = json.dumps(
        {"show_id": show_id, "seat_ids": sorted(seat_ids), "user_id": user_id},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


async def book_idempotently(
    db: AsyncSession,
    *,
    key: str,
    show_id: int,
    seat_ids: list[int],
    user_id: str,
    strategy: LockStrategy,
) -> str:
    """Return the exact JSON text of the 201 response (new or replayed).

    Raises IdempotencyKeyReused, SeatAlreadyBooked or SeatNotFound; the caller
    must roll back on any of them.
    """
    request_hash = hash_request(show_id, seat_ids, user_id)

    if not await repo.claim_key(db, user_id, key, request_hash):
        stored = await repo.get_key(db, user_id, key)
        if stored is None or stored.response_body is None:
            # Committed keys always carry a body, and nothing deletes keys yet.
            raise RuntimeError("idempotency key exists but has no stored response")
        if stored.request_hash != request_hash:
            raise IdempotencyKeyReused(key)
        return stored.response_body

    rows = await book_seats(
        db, show_id=show_id, seat_ids=seat_ids, user_id=user_id, strategy=strategy
    )
    body = BookingsCreated(
        show_id=show_id,
        user_id=user_id,
        bookings=[BookedSeat(id=r.id, seat_id=r.seat_id) for r in rows],
    ).model_dump_json()
    await repo.store_response(db, user_id, key, body)
    return body
