from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, Seat, Show, Venue

# Dates in the API are calendar days in India: every venue is there, and a UTC
# day would put a 1 AM IST kick-off on the wrong date.
DISPLAY_TIMEZONE = "Asia/Kolkata"


@dataclass(frozen=True)
class ShowSummary:
    id: int
    name: str
    venue_name: str
    starts_at: datetime
    seats_total: int
    seats_available: int
    city: str | None
    home_team: str | None
    away_team: str | None
    sale_opens_at: datetime | None
    waiting_room_enabled: bool
    min_price_paise: int | None  # cheapest seat, before the booking fee
    max_price_paise: int | None
    layout_key: str | None  # the venue's stadium drawing


async def list_shows(
    db: AsyncSession,
    *,
    city: str | None = None,
    on_date: date | None = None,
    show_id: int | None = None,
) -> list[ShowSummary]:
    """Shows with their seat counts and price range, in ONE statement.

    Seats and bookings are counted per show in two grouped subqueries, then
    LEFT JOINed so a show with no seats or no bookings still appears (count 0).
    Held seats live in Redis and are not subtracted yet.

    `city` matches the venue's city ignoring case. `on_date` is a calendar day
    in India. `show_id` narrows the list to one show (for the detail endpoint).
    """
    seats = (
        select(
            Seat.show_id,
            func.count().label("total"),
            func.min(Seat.price_paise).label("min_price"),
            func.max(Seat.price_paise).label("max_price"),
        )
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
            Venue.city,
            Show.home_team,
            Show.away_team,
            Show.sale_opens_at,
            Show.waiting_room_enabled,
            seats.c.min_price,
            seats.c.max_price,
            Venue.layout_key,
        )
        .join(Venue, Venue.id == Show.venue_id)
        .outerjoin(seats, seats.c.show_id == Show.id)
        .outerjoin(booked, booked.c.show_id == Show.id)
        .order_by(Show.starts_at, Show.id)
    )
    if city is not None:
        stmt = stmt.where(func.lower(Venue.city) == city.lower())
    if on_date is not None:
        local_start = func.timezone(DISPLAY_TIMEZONE, Show.starts_at)
        stmt = stmt.where(cast(local_start, Date) == on_date)
    if show_id is not None:
        stmt = stmt.where(Show.id == show_id)
    return [ShowSummary(*row) for row in await db.execute(stmt)]


async def show_exists(db: AsyncSession, show_id: int) -> bool:
    stmt = select(Show.id).where(Show.id == show_id)
    return (await db.execute(stmt)).first() is not None


async def waiting_room_enabled(db: AsyncSession, show_id: int) -> bool:
    """The show's own waiting-room switch. False for an unknown show."""
    stmt = select(Show.waiting_room_enabled).where(Show.id == show_id)
    return bool((await db.execute(stmt)).scalar_one_or_none())


@dataclass(frozen=True)
class BlockSummary:
    block_code: str
    stand_name: str
    level: str
    price_paise: int  # cheapest seat in the block (the seed prices a block evenly)
    seats_left: int  # not booked; holds are in Redis
    best_view_score: int | None  # best seat that is not restricted
    avg_view_score: int  # mean over every seat of the block, rounded half up


async def list_blocks(db: AsyncSession, show_id: int) -> list[BlockSummary]:
    """One row per block of a show, in layout order, in ONE grouped statement.

    Seats with no block (old flat seats) are left out.
    """
    stmt = (
        select(
            Seat.block_code,
            Seat.stand_name,
            Seat.level,
            func.min(Seat.price_paise),
            func.count(case((Booking.id.is_(None), 1))),
            func.max(Seat.view_score).filter(Seat.restricted_view.is_(False)),
            func.avg(Seat.view_score),
        )
        # LEFT JOIN: a seat with no booking still counts, with Booking.id NULL.
        .outerjoin(
            Booking,
            (Booking.show_id == Seat.show_id) & (Booking.seat_id == Seat.id),
        )
        .where(Seat.show_id == show_id, Seat.block_code.is_not(None))
        .group_by(Seat.block_code, Seat.stand_name, Seat.level)
        .order_by(func.min(Seat.id))
    )
    return [
        BlockSummary(
            code,
            stand,
            level,
            price,
            left,
            best,
            int(Decimal(avg).quantize(Decimal(1), rounding=ROUND_HALF_UP)),
        )
        for code, stand, level, price, left, best, avg in await db.execute(stmt)
    ]
