"""SQL for the load-test show. Every write here is limited to that one show."""

from datetime import UTC, datetime

from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.models import Booking, Seat, Show, Venue
from app.seed import LAYOUT_KEY, build_seat_rows

VENUE_NAME = "Benchmark venue (k6)"
SHOW_NAME = "ZZ Benchmark (k6)"  # k6/flash_sale_1k.js looks the show up by name
USER_PREFIX = "k6-"  # every user id the k6 script makes up starts with this
# Far away, so it sorts after the real matches and is always on sale.
STARTS_AT = datetime(2099, 1, 1, tzinfo=UTC)


async def find_show(conn: AsyncConnection) -> int | None:
    stmt = (
        select(Show.id)
        .join(Venue, Venue.id == Show.venue_id)
        .where(Venue.name == VENUE_NAME, Show.name == SHOW_NAME)
        .order_by(Show.id)
        .limit(1)
    )
    return (await conn.execute(stmt)).scalar_one_or_none()


async def ensure_show(conn: AsyncConnection) -> int:
    """The benchmark show with its 500 seats, creating whatever is missing."""
    show_id = await find_show(conn)
    if show_id is None:
        venue_id = (
            await conn.execute(
                insert(Venue)
                .values(name=VENUE_NAME, city="Benchmark", layout_key=LAYOUT_KEY)
                .returning(Venue.id)
            )
        ).scalar_one()
        show_id = (
            await conn.execute(
                insert(Show)
                .values(
                    venue_id=venue_id,
                    name=SHOW_NAME,
                    starts_at=STARTS_AT,
                    home_team="K6",
                    away_team="BEN",
                    waiting_room_enabled=False,
                )
                .returning(Show.id)
            )
        ).scalar_one()
    await conn.execute(
        pg_insert(Seat)
        .values(build_seat_rows(show_id, 100))
        .on_conflict_do_nothing(index_elements=["show_id", "seat_no"])
    )
    return show_id


async def clear_show(conn: AsyncConnection, show_id: int) -> None:
    """Delete everything a load test (or a manual try) left on this show."""
    holds = "SELECT id FROM holds WHERE show_id = :show"
    payments = f"SELECT id FROM payments WHERE hold_id IN ({holds})"
    # Children before parents: bookings point at payments, payments at holds.
    await conn.execute(delete(Booking).where(Booking.show_id == show_id))
    for sql in (
        f"DELETE FROM payment_attempts WHERE payment_id IN ({payments})",
        f"DELETE FROM payments WHERE hold_id IN ({holds})",
        "DELETE FROM holds WHERE show_id = :show",
        "DELETE FROM outbox WHERE CAST(payload->>'show_id' AS bigint) = :show",
    ):
        await conn.execute(text(sql), {"show": show_id})
    await conn.execute(
        text("DELETE FROM idempotency_keys WHERE starts_with(user_id, :prefix)"),
        {"prefix": USER_PREFIX},
    )
    await conn.execute(update(Seat).where(Seat.show_id == show_id).values(version=0))


async def double_booked_seats(conn: AsyncConnection, show_id: int) -> list[int]:
    """Seats with more than one confirmed booking."""
    stmt = (
        select(Booking.seat_id)
        .where(Booking.show_id == show_id, Booking.status == "confirmed")
        .group_by(Booking.seat_id)
        .having(func.count() > 1)
        .order_by(Booking.seat_id)
    )
    return list((await conn.execute(stmt)).scalars())


async def count_bookings_by(conn: AsyncConnection, show_id: int, prefix: str) -> int:
    """Booking rows of this show made by users whose id starts with `prefix`."""
    stmt = select(func.count()).where(
        Booking.show_id == show_id,
        func.starts_with(Booking.user_id, prefix),
    )
    return (await conn.execute(stmt)).scalar_one()
