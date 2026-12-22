"""Book seats all-or-nothing, with a choice of locking strategy.

The service never commits: the caller owns the transaction (slice 7 books,
consumes the hold and writes the outbox row in one transaction).

Whatever the strategy, the UNIQUE (show_id, seat_id) constraint on bookings is
the last guard against double booking.
"""

import uuid
from typing import Literal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import SeatAlreadyBooked, SeatNotFound
from app.repositories import bookings as repo

LockStrategy = Literal["pessimistic", "optimistic"]

BOOKING_UNIQUE_CONSTRAINT = "uq_bookings_show_id_seat_id"


async def book_seats(
    db: AsyncSession,
    *,
    show_id: int,
    seat_ids: list[int],
    user_id: str,
    strategy: LockStrategy | None = None,
    payment_id: uuid.UUID | None = None,
) -> list[repo.BookingRow]:
    """Book every seat for the user, or none.

    `strategy=None` uses the BOOKING_LOCK_STRATEGY setting. Raises
    SeatNotFound if a seat is not in this show and SeatAlreadyBooked if any
    seat is taken. On those errors this call has written nothing: the work
    runs inside a SAVEPOINT, so the caller's transaction stays usable.
    """
    # Sorted and de-duplicated: every request locks and updates in the same
    # order, so two requests can never wait on each other in a circle.
    ids = sorted(set(seat_ids))
    if not ids:
        raise ValueError("seat_ids must not be empty")
    chosen = strategy or get_settings().booking_lock_strategy
    if chosen not in ("pessimistic", "optimistic"):
        raise ValueError(f"unknown booking lock strategy: {chosen!r}")

    try:
        async with db.begin_nested():
            if chosen == "pessimistic":
                return await _book_pessimistic(db, show_id, ids, user_id, payment_id)
            return await _book_optimistic(db, show_id, ids, user_id, payment_id)
    except IntegrityError as exc:
        if not _is_booking_conflict(exc):
            raise
        # The savepoint is already rolled back, so the transaction is usable.
        taken = await repo.find_booked_seat_ids(db, show_id, ids)
        raise SeatAlreadyBooked(taken or ids) from exc


async def _book_pessimistic(
    db: AsyncSession,
    show_id: int,
    ids: list[int],
    user_id: str,
    payment_id: uuid.UUID | None,
) -> list[repo.BookingRow]:
    locked = await repo.lock_seats(db, show_id, ids)
    _raise_if_missing(ids, locked)
    # Row locks are held now, so nobody else can book these seats until the
    # caller ends the transaction. A new statement sees their committed rows.
    taken = await repo.find_booked_seat_ids(db, show_id, ids)
    if taken:
        raise SeatAlreadyBooked(taken)
    return await _insert(db, show_id, ids, user_id, payment_id)


async def _book_optimistic(
    db: AsyncSession,
    show_id: int,
    ids: list[int],
    user_id: str,
    payment_id: uuid.UUID | None,
) -> list[repo.BookingRow]:
    # Versions first, then bookings: the version we compare against is never
    # newer than the bookings we looked at.
    versions = await repo.read_seat_versions(db, show_id, ids)
    _raise_if_missing(ids, list(versions))
    taken = await repo.find_booked_seat_ids(db, show_id, ids)
    if taken:
        raise SeatAlreadyBooked(taken)
    for seat_id in ids:
        if await repo.bump_seat_version(db, show_id, seat_id, versions[seat_id]) == 0:
            # Someone changed this seat since we read it. No retry.
            raise SeatAlreadyBooked([seat_id])
    return await _insert(db, show_id, ids, user_id, payment_id)


async def _insert(
    db: AsyncSession,
    show_id: int,
    ids: list[int],
    user_id: str,
    payment_id: uuid.UUID | None,
) -> list[repo.BookingRow]:
    # Only a paid booking has a payment to link.
    paid = {} if payment_id is None else {"payment_id": payment_id}
    return await repo.insert_bookings(db, show_id, ids, user_id, **paid)


def _raise_if_missing(wanted: list[int], found: list[int]) -> None:
    missing = sorted(set(wanted) - set(found))
    if missing:
        raise SeatNotFound(missing)


def _is_booking_conflict(exc: IntegrityError) -> bool:
    """True only for a unique violation of the bookings (show, seat) constraint."""
    # SQLAlchemy wraps asyncpg's error; the details live on the original one.
    original = exc.orig
    for candidate in (original, getattr(original, "__cause__", None)):
        if (
            getattr(candidate, "sqlstate", None) == "23505"
            and getattr(candidate, "constraint_name", None) == BOOKING_UNIQUE_CONSTRAINT
        ):
            return True
    return False
