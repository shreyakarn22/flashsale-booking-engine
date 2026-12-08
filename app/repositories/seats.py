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
