from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, Seat, Show, Venue


@dataclass(frozen=True)
class ShowSummary:
    id: int
    name: str
    venue_name: str
    starts_at: datetime
    seats_total: int
    seats_available: int


async def list_shows(db: AsyncSession) -> list[ShowSummary]:
    """Every show with its seat counts, in ONE statement (no query per show).

    Seats and bookings are counted per show in two grouped subqueries, then
    LEFT JOINed so a show with no seats or no bookings still appears (count 0).
    Held seats live in Redis and are not subtracted yet.
    """
    seats = (
        select(Seat.show_id, func.count().label("total"))
        .group_by(Seat.show_id)
        .subquery()
    )
    booked = (
        select(Booking.show_id, func.count().label("n"))
        .group_by(Booking.show_id)
        .subquery()
    )
    total = func.coalesce(seats.c.total, 0)
    stmt = (
        select(
            Show.id,
            Show.name,
            Venue.name,
            Show.starts_at,
            total.label("seats_total"),
            (total - func.coalesce(booked.c.n, 0)).label("seats_available"),
        )
        .join(Venue, Venue.id == Show.venue_id)
        .outerjoin(seats, seats.c.show_id == Show.id)
        .outerjoin(booked, booked.c.show_id == Show.id)
        .order_by(Show.starts_at, Show.id)
    )
    return [ShowSummary(*row) for row in await db.execute(stmt)]


async def show_exists(db: AsyncSession, show_id: int) -> bool:
    stmt = select(Show.id).where(Show.id == show_id)
    return (await db.execute(stmt)).first() is not None
