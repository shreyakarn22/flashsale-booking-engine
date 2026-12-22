"""SQL for booking seats. No business rules here; those live in the service."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import BigInteger, any_, insert, literal, select, update
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, Payment, Seat, Show, Venue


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
    db: AsyncSession,
    show_id: int,
    seat_ids: list[int],
    user_id: str,
    payment_id: uuid.UUID | None = None,
) -> list[BookingRow]:
    stmt = (
        insert(Booking)
        .values(
            [
                {
                    "show_id": show_id,
                    "seat_id": s,
                    "user_id": user_id,
                    "payment_id": payment_id,
                }
                for s in seat_ids
            ]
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


@dataclass(frozen=True)
class OrderSeat:
    booking_id: uuid.UUID
    seat_id: int
    seat_no: str
    tier: str
    block_code: str | None
    stand_name: str | None
    level: str | None
    row_label: str | None
    seat_number: int | None


async def order_seats(db: AsyncSession, booking: BookingDetail) -> list[OrderSeat]:
    """Every seat bought by the same payment, in seat id order.

    A booking without a payment is an order of its own.
    """
    stmt = (
        select(
            Booking.id,
            Seat.id,
            Seat.seat_no,
            Seat.tier,
            Seat.block_code,
            Seat.stand_name,
            Seat.level,
            Seat.row_label,
            Seat.seat_number,
        )
        .join(Seat, Seat.id == Booking.seat_id)
        .order_by(Booking.seat_id)
    )
    if booking.payment_id is None:
        stmt = stmt.where(Booking.id == booking.id)
    else:
        stmt = stmt.where(Booking.payment_id == booking.payment_id)
    return [OrderSeat(*row) for row in await db.execute(stmt)]


@dataclass(frozen=True)
class MatchInfo:
    show_id: int
    name: str
    home_team: str | None
    away_team: str | None
    starts_at: datetime
    venue_name: str
    city: str | None


async def match_info(db: AsyncSession, show_id: int) -> MatchInfo:
    stmt = (
        select(
            Show.id,
            Show.name,
            Show.home_team,
            Show.away_team,
            Show.starts_at,
            Venue.name,
            Venue.city,
        )
        .join(Venue, Venue.id == Show.venue_id)
        .where(Show.id == show_id)
    )
    return MatchInfo(*(await db.execute(stmt)).one())


async def amount_paid(db: AsyncSession, payment_id: uuid.UUID) -> int:
    stmt = select(Payment.amount_paise).where(Payment.id == payment_id)
    return (await db.execute(stmt)).scalar_one()
