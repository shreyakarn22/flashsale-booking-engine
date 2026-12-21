"""The matches and stadium-seating columns, and the rules Postgres enforces."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.test_schema_constraints import assert_rejected, make_seat, make_show

SEAT_SQL = (
    "INSERT INTO seats (show_id, seat_no, tier, price_paise, block_code, stand_name, "
    "level, row_label, seat_number, view_score, restricted_view) "
    "VALUES (:s, :no, 'gold', 250000, 'N.L', 'North Pavilion', :level, 'A', :num, "
    ":view, false)"
)


def seat_params(show_id: int, **over: object) -> dict[str, object]:
    return {
        "s": show_id,
        "no": "N.L-A1",
        "level": "lower",
        "num": 1,
        "view": 80,
        **over,
    }


async def test_old_style_inserts_still_work_and_get_the_defaults(
    conn: AsyncConnection,
):
    show_id = await make_show(conn)
    seat_id = await make_seat(conn, show_id)

    show = (
        await conn.execute(
            text(
                "SELECT home_team, away_team, sale_opens_at, waiting_room_enabled "
                "FROM shows WHERE id = :id"
            ),
            {"id": show_id},
        )
    ).one()
    seat = (
        await conn.execute(
            text(
                "SELECT block_code, stand_name, level, row_label, seat_number, "
                "view_score, restricted_view FROM seats WHERE id = :id"
            ),
            {"id": seat_id},
        )
    ).one()
    assert tuple(show) == (None, None, None, False)
    assert tuple(seat) == (None, None, None, None, None, None, False)


async def test_venues_have_city_and_layout_key(conn: AsyncConnection):
    await conn.execute(
        text(
            "INSERT INTO venues (name, city, layout_key) "
            "VALUES ('Wankhede Stadium', 'Mumbai', 'ipl-bowl')"
        )
    )
    row = (
        await conn.execute(
            text("SELECT city, layout_key FROM venues WHERE name = 'Wankhede Stadium'")
        )
    ).one()
    assert tuple(row) == ("Mumbai", "ipl-bowl")


async def test_a_stadium_seat_is_stored(conn: AsyncConnection):
    show_id = await make_show(conn)
    await conn.execute(text(SEAT_SQL), seat_params(show_id))

    row = (
        await conn.execute(
            text("SELECT level, view_score FROM seats WHERE seat_no = 'N.L-A1'")
        )
    ).one()
    assert tuple(row) == ("lower", 80)


async def test_the_same_position_twice_in_one_show_is_rejected(
    conn: AsyncConnection,
):
    show_id = await make_show(conn)
    await conn.execute(text(SEAT_SQL), seat_params(show_id))

    # A different seat_no, so only the new UNIQUE can be what rejects it.
    await assert_rejected(
        conn,
        "uq_seats_show_id_block_code_row_label_seat_number",
        SEAT_SQL,
        **seat_params(show_id, no="N.L-A1-copy"),
    )


async def test_the_same_position_in_another_show_is_fine(conn: AsyncConnection):
    first = await make_show(conn)
    second = await make_show(conn)
    await conn.execute(text(SEAT_SQL), seat_params(first))
    await conn.execute(text(SEAT_SQL), seat_params(second))


@pytest.mark.parametrize("view", [-1, 101])
async def test_view_score_must_be_0_to_100(conn: AsyncConnection, view: int):
    show_id = await make_show(conn)
    await assert_rejected(
        conn,
        "ck_seats_view_score_range",
        SEAT_SQL,
        **seat_params(show_id, view=view),
    )


async def test_level_must_be_lower_or_upper(conn: AsyncConnection):
    show_id = await make_show(conn)
    await assert_rejected(
        conn,
        "ck_seats_level_allowed",
        SEAT_SQL,
        **seat_params(show_id, level="middle"),
    )
