"""Demo data: one venue, one show and 500 seats.

Run it with `uv run python -m app.seed`. It is safe to run again.
The prices are made-up demo prices, in paise.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import get_settings
from app.db import create_engine
from app.models import Seat, Show, Venue

VENUE_NAME = "Wankhede Stadium"
SHOW_NAME = "IPL final"
SHOW_STARTS_IN = timedelta(days=30)

SEATS_PER_ROW = 50
# Row letter -> (tier, price in paise). Rows A-J x 50 seats = 500 seats.
ROW_TIERS: dict[str, tuple[str, int]] = {
    **dict.fromkeys("AB", ("platinum", 500_000)),
    **dict.fromkeys("CDEF", ("gold", 250_000)),
    **dict.fromkeys("GHIJ", ("silver", 100_000)),
}


def build_seat_rows(show_id: int) -> list[dict[str, Any]]:
    return [
        {
            "show_id": show_id,
            "seat_no": f"{row}{number}",
            "tier": tier,
            "price_paise": price_paise,
        }
        for row, (tier, price_paise) in ROW_TIERS.items()
        for number in range(1, SEATS_PER_ROW + 1)
    ]


async def seed_demo_show(conn: AsyncConnection, now: datetime | None = None) -> int:
    """Make sure the demo venue, show and 500 seats exist. Returns the show id.

    It does not commit: the caller owns the transaction. Running it again
    changes nothing (and restores any seat that was deleted).
    """
    now = now or datetime.now(UTC)

    # Get-or-create by name. There is no UNIQUE on these names, so two runs at
    # the very same moment could create duplicates; fine for a one-person CLI.
    venue_id = (
        await conn.execute(
            select(Venue.id).where(Venue.name == VENUE_NAME).order_by(Venue.id).limit(1)
        )
    ).scalar_one_or_none()
    if venue_id is None:
        venue_id = (
            await conn.execute(
                insert(Venue).values(name=VENUE_NAME).returning(Venue.id)
            )
        ).scalar_one()

    show_id = (
        await conn.execute(
            select(Show.id)
            .where(Show.venue_id == venue_id, Show.name == SHOW_NAME)
            .order_by(Show.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if show_id is None:
        show_id = (
            await conn.execute(
                insert(Show)
                .values(
                    venue_id=venue_id,
                    name=SHOW_NAME,
                    starts_at=now + SHOW_STARTS_IN,
                )
                .returning(Show.id)
            )
        ).scalar_one()

    # One statement, 500 rows. A seat that already exists is skipped; the
    # UNIQUE (show_id, seat_no) constraint makes this safe even if run twice.
    await conn.execute(
        insert(Seat)
        .values(build_seat_rows(show_id))
        .on_conflict_do_nothing(index_elements=["show_id", "seat_no"])
    )
    return show_id


async def main() -> None:
    engine = create_engine(get_settings())
    try:
        # begin() commits when the block ends and rolls back on an error.
        async with engine.begin() as conn:
            show_id = await seed_demo_show(conn)
            seat_count = (
                await conn.execute(
                    select(func.count())
                    .select_from(Seat)
                    .where(Seat.show_id == show_id)
                )
            ).scalar_one()
        print(f"Seeded show {show_id} ({SHOW_NAME}): {seat_count} seats")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
