"""SQL for booking seats. No business rules here; those live in the service."""

import uuid
from dataclasses import dataclass

from sqlalchemy import BigInteger, any_, insert, literal, select, update
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, Seat


@dataclass(frozen=True)
class BookingRow:
    id: uuid.UUID
    seat_id: int


def _any_of(seat_ids: list[int]):
    # `id = ANY($1)` with the ids sent as one Postgres array parameter.
    return any_(literal(seat_ids, ARRAY(BigInteger)))


async def lock_seats(db: AsyncSession, show_id: int, seat_ids: list[int]) -> list[int]:
    """Lock these seats of the show (SELECT ... FOR UPDATE) and return their ids.

    ORDER BY id: every request must take its row locks in the same order.
    Seats that are missing or belong to another show are simply not returned.
    """
    stmt = (
        select(Seat.id)
        .where(Seat.show_id == show_id, Seat.id == _any_of(seat_ids))
        .order_by(Seat.id)
        .with_for_update()
    )
    return list((await db.execute(stmt)).scalars())


async def read_seat_versions(
    db: AsyncSession, show_id: int, seat_ids: list[int]
) -> dict[int, int]:
    """Current version of each seat, read without taking any lock."""
    stmt = select(Seat.id, Seat.version).where(
        Seat.show_id == show_id, Seat.id == _any_of(seat_ids)
    )
    return {seat_id: version for seat_id, version in await db.execute(stmt)}


async def bump_seat_version(
    db: AsyncSession, show_id: int, seat_id: int, seen_version: int
) -> int:
    """version = version + 1 only if it is still `seen_version`; returns rowcount."""
    stmt = (
        update(Seat)
        .where(
            Seat.show_id == show_id,
            Seat.id == seat_id,
            Seat.version == seen_version,
        )
        .values(version=Seat.version + 1)
    )
    return (await db.execute(stmt)).rowcount


async def find_booked_seat_ids(
    db: AsyncSession, show_id: int, seat_ids: list[int]
) -> list[int]:
    stmt = (
        select(Booking.seat_id)
        .where(Booking.show_id == show_id, Booking.seat_id == _any_of(seat_ids))
        .order_by(Booking.seat_id)
    )
    return list((await db.execute(stmt)).scalars())


async def insert_bookings(
    db: AsyncSession, show_id: int, seat_ids: list[int], user_id: str
) -> list[BookingRow]:
    stmt = (
        insert(Booking)
        .values(
            [{"show_id": show_id, "seat_id": s, "user_id": user_id} for s in seat_ids]
        )
        .returning(Booking.id, Booking.seat_id)
    )
    rows = (await db.execute(stmt)).all()
    return sorted(
        (BookingRow(id=r.id, seat_id=r.seat_id) for r in rows), key=lambda r: r.seat_id
    )


@dataclass(frozen=True)
class BookingDetail:
    id: uuid.UUID
    show_id: int
    seat_id: int
    user_id: str
    status: str
    payment_id: uuid.UUID | None


async def get_booking(db: AsyncSession, booking_id: uuid.UUID) -> BookingDetail | None:
    stmt = select(
        Booking.id,
        Booking.show_id,
        Booking.seat_id,
        Booking.user_id,
        Booking.status,
        Booking.payment_id,
    ).where(Booking.id == booking_id)
    row = (await db.execute(stmt)).first()
    return BookingDetail(*row) if row else None
