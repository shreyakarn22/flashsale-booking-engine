"""The availability query: every seat of one show, with a booked flag."""

import dataclasses
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.repositories.seats import SeatAvailability, list_seat_availability
from app.seed import seed_matches
from tests.test_schema_constraints import INSERT_BOOKING, make_seat, make_show

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
FIRST_SEAT = "N.L-A1"  # first seat of the hot match


async def seed_demo_show(conn: AsyncConnection, now: datetime) -> int:
    """Seed the demo matches and return the hot one (500 seats, none booked)."""
    return (await seed_matches(conn, now=now))[0]


async def book(conn: AsyncConnection, show_id: int, seat_id: int) -> None:
    await conn.execute(
        text(INSERT_BOOKING),
        {"show": show_id, "seat": seat_id, "user": "u1", "pay": None},
    )


def seat_id_of(seats: list[SeatAvailability], seat_no: str) -> int:
    return next(s.id for s in seats if s.seat_no == seat_no)


async def test_seeded_show_has_500_seats_and_none_booked(conn: AsyncConnection):
    show_id = await seed_demo_show(conn, now=NOW)

    seats = await list_seat_availability(conn, show_id)

    assert len(seats) == 500
    assert all(s.booked is False for s in seats)


async def test_one_booking_marks_exactly_that_seat(conn: AsyncConnection):
    show_id = await seed_demo_show(conn, now=NOW)
    before = await list_seat_availability(conn, show_id)
    a1 = seat_id_of(before, FIRST_SEAT)

    await book(conn, show_id, a1)
    after = await list_seat_availability(conn, show_id)

    assert len(after) == 500  # a booking must not add or drop rows
    assert [s.seat_no for s in after if s.booked] == [FIRST_SEAT]


async def test_a_booking_in_one_show_does_not_book_the_same_seat_no_in_another(
    conn: AsyncConnection,
):
    show_1 = await seed_demo_show(conn, now=NOW)
    show_2 = await make_show(conn)
    await make_seat(conn, show_2, seat_no=FIRST_SEAT)
    a1_of_show_1 = seat_id_of(await list_seat_availability(conn, show_1), FIRST_SEAT)

    await book(conn, show_1, a1_of_show_1)

    show_1_seats = await list_seat_availability(conn, show_1)
    show_2_seats = await list_seat_availability(conn, show_2)
    assert next(s for s in show_1_seats if s.seat_no == FIRST_SEAT).booked is True
    assert [(s.seat_no, s.booked) for s in show_2_seats] == [(FIRST_SEAT, False)]


async def test_seats_come_back_in_id_order(conn: AsyncConnection):
    show_id = await seed_demo_show(conn, now=NOW)

    seats = await list_seat_availability(conn, show_id)

    ids = [s.id for s in seats]
    assert ids == sorted(ids)


async def test_rows_carry_seat_details(conn: AsyncConnection):
    show_id = await seed_demo_show(conn, now=NOW)

    seats = await list_seat_availability(conn, show_id)

    a1 = next(s for s in seats if s.seat_no == FIRST_SEAT)
    assert (a1.tier, a1.price_paise) == ("platinum", 695_000)
    assert (a1.block_code, a1.level, a1.row_label, a1.seat_number) == (
        "N.L",
        "lower",
        "A",
        1,
    )


async def test_rows_are_frozen(conn: AsyncConnection):
    show_id = await seed_demo_show(conn, now=NOW)
    seat = (await list_seat_availability(conn, show_id))[0]

    with pytest.raises(dataclasses.FrozenInstanceError):
        seat.booked = True  # type: ignore[misc]


async def test_unknown_show_returns_no_seats(conn: AsyncConnection):
    assert await list_seat_availability(conn, show_id=999_999) == []
