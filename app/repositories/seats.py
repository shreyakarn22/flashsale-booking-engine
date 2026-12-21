from dataclasses import dataclass

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.models import Booking, Seat


@dataclass(frozen=True)
class SeatAvailability:
    id: int
    seat_no: str
    tier: str
    price_paise: int
    booked: bool
    # Stadium position; None for old flat seats.
    block_code: str | None
    level: str | None
    row_label: str | None
    seat_number: int | None
    view_score: int | None
    restricted_view: bool


async def list_seat_availability(
    db: AsyncSession | AsyncConnection, show_id: int
) -> list[SeatAvailability]:
    """Every seat of one show, in id order, with a `booked` flag.

    Booked means a row exists in `bookings`. Seats that are only held live in
    Redis and are not known here. An unknown show gives an empty list.
    """
    stmt = (
        select(
            Seat.id,
            Seat.seat_no,
            Seat.tier,
            Seat.price_paise,
            Booking.id.is_not(None).label("booked"),
            Seat.block_code,
            Seat.level,
            Seat.row_label,
            Seat.seat_number,
            Seat.view_score,
            Seat.restricted_view,
        )
        # LEFT JOIN: a seat with no booking still comes back, with Booking.id NULL.
        .outerjoin(
            Booking,
            and_(Booking.show_id == Seat.show_id, Booking.seat_id == Seat.id),
        )
        .where(Seat.show_id == show_id)
        .order_by(Seat.id)
    )
    result = await db.execute(stmt)
    return [SeatAvailability(*row) for row in result]


@dataclass(frozen=True)
class SeatStates:
    missing: list[int]  # not seats of this show
    booked: list[int]  # already in `bookings`


async def seat_states(
    db: AsyncSession | AsyncConnection, show_id: int, seat_ids: list[int]
) -> SeatStates:
    """Which of `seat_ids` do not exist in the show, and which are booked."""
    found = set(
        (
            await db.execute(
                select(Seat.id).where(Seat.show_id == show_id, Seat.id.in_(seat_ids))
            )
        ).scalars()
    )
    booked = set(
        (
            await db.execute(
                select(Booking.seat_id).where(
                    Booking.show_id == show_id, Booking.seat_id.in_(seat_ids)
                )
            )
        ).scalars()
    )
    return SeatStates(
        missing=sorted(set(seat_ids) - found), booked=sorted(booked & found)
    )
