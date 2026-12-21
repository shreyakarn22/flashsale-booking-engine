"""The demo seed: 3 venues, 6 matches, a 500-seat stadium layout, safe to re-run."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.seed import BLOCKS, MATCHES, seed_matches

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)

HOT = "Mumbai vs Chennai"


async def one(conn: AsyncConnection, sql: str, **params: object):
    return (await conn.execute(text(sql), params)).scalar_one()


async def rows(conn: AsyncConnection, sql: str, **params: object):
    return [tuple(r) for r in await conn.execute(text(sql), params)]


async def table_counts(conn: AsyncConnection) -> tuple[int, int, int, int]:
    return tuple(  # type: ignore[return-value]
        [
            await one(conn, f"SELECT count(*) FROM {t}")
            for t in ("venues", "shows", "seats", "bookings")
        ]
    )


async def hot_show_id(conn: AsyncConnection) -> int:
    return await one(conn, "SELECT id FROM shows WHERE name = :n", n=HOT)


# --- the layout itself (pure data) -------------------------------------------


def test_the_layout_has_12_blocks_and_exactly_500_seats():
    assert len(BLOCKS) == 12
    assert sum(sum(b.row_lengths) for b in BLOCKS) == 500


def test_block_sizes_are_42_for_angled_and_41_for_straight_blocks():
    sizes = {(b.straight, sum(b.row_lengths)) for b in BLOCKS}
    assert sizes == {(False, 42), (True, 41)}
    assert sum(b.straight for b in BLOCKS) == 4


def test_every_block_has_five_rows():
    assert {len(b.row_lengths) for b in BLOCKS} == {5}


def test_block_codes_are_unique():
    assert len({b.code for b in BLOCKS}) == 12


def test_there_are_six_matches_with_the_prototype_kinds():
    assert [m.kind for m in MATCHES] == [
        "hot",
        "filling_fast",
        "opens_later",
        "on_sale",
        "sold_out",
        "on_sale",
    ]


# --- what lands in the database ----------------------------------------------


async def test_seed_creates_3_venues_6_shows_and_3000_seats(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)

    venues = await rows(conn, "SELECT name, city, layout_key FROM venues ORDER BY id")
    assert venues == [
        ("Wankhede Stadium", "Mumbai", "ipl-bowl"),
        ("M. Chinnaswamy Stadium", "Bengaluru", "ipl-bowl"),
        ("M. A. Chidambaram Stadium", "Chennai", "ipl-bowl"),
    ]
    assert await one(conn, "SELECT count(*) FROM shows") == 6
    assert await one(conn, "SELECT count(*) FROM seats") == 3000


async def test_every_match_has_exactly_500_seats(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)

    counts = await rows(conn, "SELECT count(*) FROM seats GROUP BY show_id")
    assert counts == [(500,)] * 6


async def test_the_hot_match_has_12_blocks_with_42_or_41_seats(
    conn: AsyncConnection,
):
    await seed_matches(conn, now=NOW)
    show_id = await hot_show_id(conn)

    per_block = await rows(
        conn,
        "SELECT count(*) FROM seats WHERE show_id = :s GROUP BY block_code",
        s=show_id,
    )
    assert len(per_block) == 12
    assert sorted(n for (n,) in per_block) == [41] * 4 + [42] * 8


async def test_rows_run_a_to_e_with_the_expected_lengths(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)
    show_id = await hot_show_id(conn)

    angled = await rows(
        conn,
        "SELECT row_label, count(*), min(seat_number), max(seat_number) FROM seats "
        "WHERE show_id = :s AND block_code = 'NE.L' GROUP BY row_label "
        "ORDER BY row_label",
        s=show_id,
    )
    assert angled == [
        ("A", 7, 1, 7),
        ("B", 8, 1, 8),
        ("C", 8, 1, 8),
        ("D", 9, 1, 9),
        ("E", 10, 1, 10),
    ]


async def test_seats_carry_stand_level_and_a_unique_seat_no(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)
    show_id = await hot_show_id(conn)

    row = (
        await rows(
            conn,
            "SELECT stand_name, level, tier, seat_no FROM seats "
            "WHERE show_id = :s AND block_code = 'N.L' AND row_label = 'A' "
            "AND seat_number = 1",
            s=show_id,
        )
    )[0]
    assert row == ("North Pavilion", "lower", "platinum", "N.L-A1")
    levels = await rows(conn, "SELECT DISTINCT level FROM seats ORDER BY level")
    assert levels == [("lower",), ("upper",)]


async def test_prices_follow_the_block_and_the_city(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)

    prices = dict(
        await rows(
            conn,
            "SELECT v.city, min(s.price_paise) FROM seats s "
            "JOIN shows sh ON sh.id = s.show_id JOIN venues v ON v.id = sh.venue_id "
            "GROUP BY v.city",
        )
    )
    # Cheapest block (upper corner stands): 1500 rupees in Mumbai, x120% in
    # Bengaluru, x90% in Chennai. Stored in paise.
    assert prices == {
        "Mumbai": 150_000,
        "Bengaluru": 180_000,
        "Chennai": 135_000,
    }


async def test_view_scores_are_in_range_and_restricted_seats_are_where_expected(
    conn: AsyncConnection,
):
    await seed_matches(conn, now=NOW)
    show_id = await hot_show_id(conn)

    low, high = (
        await rows(
            conn,
            "SELECT min(view_score), max(view_score) FROM seats WHERE show_id = :s",
            s=show_id,
        )
    )[0]
    assert 0 <= low < high <= 100
    restricted = await rows(
        conn,
        "SELECT DISTINCT block_code, row_label FROM seats "
        "WHERE restricted_view ORDER BY 1",
    )
    assert restricted == [("N.L", "A"), ("S.L", "A")]
    # 5 restricted seats (index 1..5 of 7) in each of the 2 blocks, in each show.
    assert await one(conn, "SELECT count(*) FROM seats WHERE restricted_view") == 60


async def test_a_known_seat_has_the_hand_computed_view_score(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)
    show_id = await hot_show_id(conn)

    # N.L: stand view 4.8 -> 96. Row A adds -6. Seat 4 of 7 is the centre and is
    # restricted (-35): 55. Seat 1 is 3 from the centre: 96 - 6 - 1.8 = 88.2 -> 88.
    scores = dict(
        await rows(
            conn,
            "SELECT seat_number, view_score FROM seats WHERE show_id = :s "
            "AND block_code = 'N.L' AND row_label = 'A'",
            s=show_id,
        )
    )
    assert scores[4] == 55
    assert scores[1] == 88
    assert scores[7] == 88


async def test_the_hot_match_has_the_waiting_room_and_nothing_is_booked(
    conn: AsyncConnection,
):
    await seed_matches(conn, now=NOW)

    flags = await rows(conn, "SELECT name, waiting_room_enabled FROM shows ORDER BY id")
    assert [n for n, on in flags if on] == [HOT]
    show_id = await hot_show_id(conn)
    assert (
        await one(conn, "SELECT count(*) FROM bookings WHERE show_id = :s", s=show_id)
        == 0
    )


async def test_the_hot_match_is_the_first_show_created(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)

    first = await one(conn, "SELECT name FROM shows ORDER BY id LIMIT 1")
    assert first == HOT


async def test_prebooked_matches(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)

    booked = dict(
        await rows(
            conn,
            "SELECT sh.name, count(b.id) FROM shows sh "
            "LEFT JOIN bookings b ON b.show_id = sh.id GROUP BY sh.name",
        )
    )
    assert booked["Bengaluru vs Kolkata"] == 425  # 85%: 75 seats left
    assert booked["Bengaluru vs Hyderabad"] == 500  # sold out
    assert booked["Chennai vs Rajasthan"] == 0
    assert booked[HOT] == 0


async def test_only_the_opens_later_match_has_a_sale_start(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)

    opens = await rows(
        conn,
        "SELECT name, sale_opens_at FROM shows WHERE sale_opens_at IS NOT NULL",
    )
    assert opens == [("Chennai vs Rajasthan", NOW + timedelta(hours=6))]


async def test_teams_and_start_times(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)

    row = (
        await rows(
            conn,
            "SELECT home_team, away_team, starts_at FROM shows WHERE name = :n",
            n=HOT,
        )
    )[0]
    assert row[:2] == ("MI", "CSK")
    # Day 1 after "now" (21 Dec in India) at 19:30 IST = 14:00 UTC.
    assert row[2] == datetime(2026, 12, 21, 14, 0, tzinfo=UTC)
    # Every match starts in the future.
    assert await one(conn, "SELECT min(starts_at) FROM shows") > NOW


async def test_running_the_seed_twice_changes_nothing(conn: AsyncConnection):
    first = await seed_matches(conn, now=NOW)
    counts = await table_counts(conn)
    ids = await rows(conn, "SELECT id FROM seats ORDER BY id")

    # A later "now": a second run must not move starts_at or sale_opens_at.
    second = await seed_matches(conn, now=NOW + timedelta(days=3))

    assert second == first
    assert await table_counts(conn) == counts == (3, 6, 3000, 925 + 0)
    assert await rows(conn, "SELECT id FROM seats ORDER BY id") == ids
    assert await one(conn, "SELECT min(starts_at) FROM shows") > NOW
    assert await one(conn, "SELECT min(starts_at) FROM shows") < NOW + timedelta(days=2)


async def test_running_the_seed_again_restores_deleted_seats(conn: AsyncConnection):
    await seed_matches(conn, now=NOW)
    show_id = await hot_show_id(conn)
    await conn.execute(
        text("DELETE FROM seats WHERE show_id = :s AND seat_no = 'N.L-A1'"),
        {"s": show_id},
    )

    await seed_matches(conn, now=NOW)

    assert (
        await one(conn, "SELECT count(*) FROM seats WHERE show_id = :s", s=show_id)
        == 500
    )


@pytest.mark.parametrize("seat_no", ["N.L-A1", "NW.U-E10"])
async def test_first_and_last_seats_exist(conn: AsyncConnection, seat_no: str):
    await seed_matches(conn, now=NOW)
    show_id = await hot_show_id(conn)

    assert (
        await one(
            conn,
            "SELECT count(*) FROM seats WHERE show_id = :s AND seat_no = :n",
            s=show_id,
            n=seat_no,
        )
        == 1
    )
