"""Demo data: 3 venues, 6 matches, and a 500-seat stadium layout per match.

Run it with `uv run python -m app.seed`. It is safe to run again.
The prices are made-up demo prices, in paise.

Every match uses the same layout (`BLOCKS`): 6 stands x lower/upper tier = 12
blocks, 5 rows (A-E) each, 500 seats in all. The first match (Mumbai vs
Chennai) is the "hot" one with the waiting room on; the load tests and the
concurrency tests target it.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, Literal

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import get_settings
from app.db import create_engine
from app.models import Seat, Show, Venue
from app.services.catalog import view_score

# India has no daylight saving, so a fixed offset is exact.
IST = timezone(timedelta(hours=5, minutes=30))
LAYOUT_KEY = "ipl-bowl"
SALE_OPENS_IN = timedelta(hours=6)
SEED_USER = "seed"  # user_id of the pre-made bookings

# Price bands for the old `tier` column, cheapest first. A seat gets the band
# of its block's price rank within the show.
PRICE_BANDS = ("standard", "bronze", "silver", "gold", "platinum")


@dataclass(frozen=True)
class Block:
    code: str  # "N.L"
    stand_name: str  # "North Pavilion"
    level: Literal["lower", "upper"]
    straight: bool  # straight behind the bowler's arm (the pavilion ends)
    stand_view_tenths: int  # stand view x 10, from the prototype (4.8 -> 48)
    price_rupees: int  # base price in the Mumbai venue
    row_lengths: tuple[int, ...]  # seats in rows A, B, C ... (A nearest the ground)

    @property
    def upper(self) -> bool:
        return self.level == "upper"


# (code, name, straight, (lower rupees, lower view), (upper rupees, upper view)).
# The prototype's numbers: Booking.dc.html and Match.dc.html.
_STANDS = [
    ("N", "North Pavilion", True, (6950, 48), (4500, 47)),
    ("NE", "North-East", False, (2500, 40), (1500, 38)),
    ("SE", "South-East", False, (2500, 40), (1500, 38)),
    ("S", "South Stand", True, (3500, 45), (2500, 44)),
    ("SW", "South-West", False, (2500, 40), (1500, 38)),
    ("NW", "North-West", False, (2500, 40), (1500, 38)),
]
# Rows get longer going away from the ground. 8 x 42 + 4 x 41 = 500 seats. No
# aisle inside a block: the gaps between blocks are the aisles.
ANGLED_ROWS = (7, 8, 8, 9, 10)
STRAIGHT_ROWS = (7, 8, 8, 9, 9)

BLOCKS: list[Block] = [
    Block(
        code=f"{code}.{level[0].upper()}",
        stand_name=name,
        level=level,  # type: ignore[arg-type]
        straight=straight,
        stand_view_tenths=view,
        price_rupees=rupees,
        row_lengths=STRAIGHT_ROWS if straight else ANGLED_ROWS,
    )
    for code, name, straight, lower, upper in _STANDS
    for level, (rupees, view) in (("lower", lower), ("upper", upper))
]

# (name, city, price percent of the Mumbai price table)
VENUES = [
    ("Wankhede Stadium", "Mumbai", 100),
    ("M. Chinnaswamy Stadium", "Bengaluru", 120),
    ("M. A. Chidambaram Stadium", "Chennai", 90),
]


@dataclass(frozen=True)
class Match:
    name: str
    venue: str
    home: str
    away: str
    day: int  # days after today (in India)
    hour: int  # kick-off in IST
    minute: int
    kind: Literal["hot", "filling_fast", "opens_later", "on_sale", "sold_out"]


# The prototype's six matches. The hot one is first so it gets the lowest id.
MATCHES = [
    Match("Mumbai vs Chennai", "Wankhede Stadium", "MI", "CSK", 1, 19, 30, "hot"),
    Match(
        "Bengaluru vs Kolkata",
        "M. Chinnaswamy Stadium",
        "RCB",
        "KKR",
        2,
        15,
        30,
        "filling_fast",
    ),
    Match(
        "Chennai vs Rajasthan",
        "M. A. Chidambaram Stadium",
        "CSK",
        "RR",
        4,
        19,
        30,
        "opens_later",
    ),
    Match("Mumbai vs Delhi", "Wankhede Stadium", "MI", "DC", 6, 19, 30, "on_sale"),
    Match(
        "Bengaluru vs Hyderabad",
        "M. Chinnaswamy Stadium",
        "RCB",
        "SRH",
        8,
        19,
        30,
        "sold_out",
    ),
    Match(
        "Chennai vs Gujarat",
        "M. A. Chidambaram Stadium",
        "CSK",
        "GT",
        9,
        15,
        30,
        "on_sale",
    ),
]


def starts_at(match: Match, now: datetime) -> datetime:
    """Kick-off in UTC: `match.day` days after today's date in India."""
    day = now.astimezone(IST).date() + timedelta(days=match.day)
    local = datetime(day.year, day.month, day.day, match.hour, match.minute, tzinfo=IST)
    return local.astimezone(UTC)


def build_seat_rows(show_id: int, price_percent: int) -> list[dict[str, Any]]:
    """All 500 seats of one match, in block order, row order, seat order."""
    # Whole rupees (every table price x 90, 100 or 120 percent is a whole number).
    prices = {b.code: b.price_rupees * price_percent // 100 for b in BLOCKS}
    ranked = sorted(set(prices.values()))
    band = {price: PRICE_BANDS[i] for i, price in enumerate(ranked)}
    rows: list[dict[str, Any]] = []
    for block in BLOCKS:
        price_paise = prices[block.code] * 100
        for row, length in enumerate(block.row_lengths):
            label = "ABCDE"[row]
            for seat in range(length):
                score = view_score(
                    stand_view_tenths=block.stand_view_tenths,
                    upper=block.upper,
                    straight=block.straight,
                    row=row,
                    seat=seat,
                    row_len=length,
                )
                rows.append(
                    {
                        "show_id": show_id,
                        "seat_no": f"{block.code}-{label}{seat + 1}",
                        "tier": band[prices[block.code]],
                        "price_paise": price_paise,
                        "block_code": block.code,
                        "stand_name": block.stand_name,
                        "level": block.level,
                        "row_label": label,
                        "seat_number": seat + 1,
                        "view_score": score.score,
                        "restricted_view": score.restricted,
                    }
                )
    return rows


async def _get_or_create_venue(conn: AsyncConnection, name: str, city: str) -> int:
    # Get-or-create by name. There is no UNIQUE on venue names, so two runs at
    # the very same moment could create duplicates; fine for a one-person CLI.
    venue_id = (
        await conn.execute(
            select(Venue.id).where(Venue.name == name).order_by(Venue.id).limit(1)
        )
    ).scalar_one_or_none()
    if venue_id is None:
        venue_id = (
            await conn.execute(
                insert(Venue)
                .values(name=name, city=city, layout_key=LAYOUT_KEY)
                .returning(Venue.id)
            )
        ).scalar_one()
    return venue_id


async def _get_or_create_show(
    conn: AsyncConnection, venue_id: int, match: Match, now: datetime
) -> int:
    show_id = (
        await conn.execute(
            select(Show.id)
            .where(Show.venue_id == venue_id, Show.name == match.name)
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
                    name=match.name,
                    starts_at=starts_at(match, now),
                    home_team=match.home,
                    away_team=match.away,
                    sale_opens_at=(
                        now + SALE_OPENS_IN if match.kind == "opens_later" else None
                    ),
                    waiting_room_enabled=match.kind == "hot",
                )
                .returning(Show.id)
            )
        ).scalar_one()
    return show_id


async def _prebook(conn: AsyncConnection, show_id: int, every: int, booked: int):
    """Book the seats whose position (by id) mod `every` is below `booked`."""
    await conn.execute(
        text(
            "INSERT INTO bookings (show_id, seat_id, user_id) "
            "SELECT show_id, id, :user FROM ("
            "  SELECT show_id, id, row_number() OVER (ORDER BY id) - 1 AS pos "
            "  FROM seats WHERE show_id = :show"
            ") AS ordered WHERE pos % :every < :booked "
            "ON CONFLICT (show_id, seat_id) DO NOTHING"
        ),
        {"user": SEED_USER, "show": show_id, "every": every, "booked": booked},
    )


async def seed_matches(conn: AsyncConnection, now: datetime | None = None) -> list[int]:
    """Make sure the venues, matches, seats and pre-made bookings exist.

    Returns the show ids in MATCHES order. It does not commit: the caller owns
    the transaction. Running it again changes nothing (and restores any seat or
    pre-made booking that was deleted); an existing show keeps its start time.
    """
    now = now or datetime.now(UTC)
    percent = {name: pct for name, _, pct in VENUES}
    venue_ids = {
        name: await _get_or_create_venue(conn, name, city) for name, city, _ in VENUES
    }
    show_ids: list[int] = []
    for match in MATCHES:
        show_id = await _get_or_create_show(conn, venue_ids[match.venue], match, now)
        show_ids.append(show_id)
        # One statement, 500 rows. A seat that already exists is skipped; the
        # UNIQUE (show_id, seat_no) constraint makes this safe to repeat.
        await conn.execute(
            insert(Seat)
            .values(build_seat_rows(show_id, percent[match.venue]))
            .on_conflict_do_nothing(index_elements=["show_id", "seat_no"])
        )
        if match.kind == "sold_out":
            await _prebook(conn, show_id, every=1, booked=1)
        elif match.kind == "filling_fast":
            await _prebook(conn, show_id, every=20, booked=17)  # 85% sold
    return show_ids


async def main() -> None:
    engine = create_engine(get_settings())
    try:
        # begin() commits when the block ends and rolls back on an error.
        async with engine.begin() as conn:
            show_ids = await seed_matches(conn)
            seat_count = (
                await conn.execute(
                    select(func.count())
                    .select_from(Seat)
                    .where(Seat.show_id == show_ids[0])
                )
            ).scalar_one()
        print(
            f"Seeded {len(show_ids)} matches; the hot match is show {show_ids[0]} "
            f"({MATCHES[0].name}): {seat_count} seats"
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
