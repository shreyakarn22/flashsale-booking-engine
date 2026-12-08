"""The demo seed: 1 venue, 1 show, 500 seats, and safe to run twice."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.seed import seed_demo_show

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


async def count_rows(conn: AsyncConnection) -> tuple[int, int, int]:
    row = (
        await conn.execute(
            text(
                "SELECT (SELECT count(*) FROM venues), "
                "(SELECT count(*) FROM shows), (SELECT count(*) FROM seats)"
            )
        )
    ).one()
    return tuple(row)


async def seat_ids(conn: AsyncConnection) -> list[int]:
    rows = await conn.execute(text("SELECT id FROM seats ORDER BY id"))
    return [i for (i,) in rows]


async def test_seed_creates_one_venue_one_show_and_500_seats(conn: AsyncConnection):
    await seed_demo_show(conn, now=NOW)

    assert await count_rows(conn) == (1, 1, 500)


async def test_seed_uses_the_demo_names_and_starts_30_days_after_now(
    conn: AsyncConnection,
):
    show_id = await seed_demo_show(conn, now=NOW)

    row = (
        await conn.execute(
            text(
                "SELECT v.name, s.name, s.starts_at FROM shows s "
                "JOIN venues v ON v.id = s.venue_id WHERE s.id = :id"
            ),
            {"id": show_id},
        )
    ).one()
    assert row == ("Wankhede Stadium", "IPL final", NOW + timedelta(days=30))


async def test_running_the_seed_twice_changes_nothing(conn: AsyncConnection):
    first_show = await seed_demo_show(conn, now=NOW)
    ids_after_first = await seat_ids(conn)

    # A later "now": if the second run touched starts_at, we would see it.
    second_show = await seed_demo_show(conn, now=NOW + timedelta(days=5))

    assert second_show == first_show
    assert await count_rows(conn) == (1, 1, 500)
    assert await seat_ids(conn) == ids_after_first
    starts_at = (
        await conn.execute(
            text("SELECT starts_at FROM shows WHERE id = :id"), {"id": first_show}
        )
    ).scalar_one()
    assert starts_at == NOW + timedelta(days=30)


async def test_running_the_seed_again_restores_deleted_seats(conn: AsyncConnection):
    await seed_demo_show(conn, now=NOW)
    await conn.execute(text("DELETE FROM seats WHERE seat_no IN ('A1', 'J50')"))
    assert (await count_rows(conn))[2] == 498

    await seed_demo_show(conn, now=NOW)

    assert await count_rows(conn) == (1, 1, 500)


async def test_seat_numbers_are_a1_to_j50(conn: AsyncConnection):
    await seed_demo_show(conn, now=NOW)

    rows = await conn.execute(text("SELECT seat_no FROM seats"))
    expected = {f"{row}{n}" for row in "ABCDEFGHIJ" for n in range(1, 51)}
    assert {seat_no for (seat_no,) in rows} == expected


@pytest.mark.parametrize(
    ("seat_no", "tier", "price_paise"),
    [
        ("A1", "platinum", 500_000),
        ("B50", "platinum", 500_000),
        ("C1", "gold", 250_000),
        ("F50", "gold", 250_000),
        ("G1", "silver", 100_000),
        ("J50", "silver", 100_000),
    ],
)
async def test_tier_and_price_follow_the_row(
    conn: AsyncConnection, seat_no: str, tier: str, price_paise: int
):
    await seed_demo_show(conn, now=NOW)

    row = (
        await conn.execute(
            text("SELECT tier, price_paise FROM seats WHERE seat_no = :n"),
            {"n": seat_no},
        )
    ).one()
    assert row == (tier, price_paise)


async def test_seats_per_tier(conn: AsyncConnection):
    await seed_demo_show(conn, now=NOW)

    rows = await conn.execute(
        text("SELECT tier, count(*) FROM seats GROUP BY tier ORDER BY tier")
    )
    assert dict(rows.all()) == {"platinum": 100, "gold": 200, "silver": 200}
