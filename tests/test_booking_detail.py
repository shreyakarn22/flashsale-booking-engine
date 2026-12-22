"""GET /bookings/{id}: the whole order, for the ticket page."""

from collections.abc import AsyncIterator

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import text

from tests.conftest import CommittedShow, build_api
from tests.hold_utils import post_booking
from tests.payment_utils import ALL_IN, SECRET, send_event, start_payment


@pytest.fixture
async def api(
    committed_show: CommittedShow, redis_client: Redis
) -> AsyncIterator[httpx.AsyncClient]:
    async with build_api(
        committed_show, redis=redis_client, webhook_secret=SECRET
    ) as c:
        yield c


async def paid_order(api, w: CommittedShow, seats: list[int]) -> list[str]:
    """Hold, pay and confirm: the booking id of every seat, in seat order."""
    started, _, _ = await start_payment(api, w, seats)
    await send_event(api, started["gateway_session_id"], "succeeded")
    async with w.engine.connect() as c:
        rows = await c.execute(
            text("SELECT id FROM bookings WHERE payment_id = :p ORDER BY seat_id"),
            {"p": started["payment_id"]},
        )
        return [str(i) for i in rows.scalars()]


async def test_every_id_of_a_three_seat_order_returns_the_whole_order(
    api, committed_show: CommittedShow
):
    seats = committed_show.seat_ids[:3]
    ids = await paid_order(api, committed_show, seats)

    answers = [(await api.get(f"/bookings/{i}")).json() for i in ids]

    for booking_id, seat_id, data in zip(ids, seats, answers, strict=True):
        assert data["id"] == booking_id
        assert data["seat_id"] == seat_id
        assert [s["seat_id"] for s in data["seats"]] == seats
        assert [s["booking_id"] for s in data["seats"]] == ids
        assert data["total_paise"] == 3 * ALL_IN
        assert data["qr_payload"] == ids[0]
    payment_id = answers[0]["payment_id"]
    payment = (await api.get(f"/payments/{payment_id}")).json()
    assert payment["booking_id"] == ids[0]


async def test_the_ticket_names_the_match_and_the_seats(
    api, committed_show: CommittedShow
):
    async with committed_show.engine.begin() as c:
        await c.execute(
            text("UPDATE shows SET home_team='MI', away_team='CSK' WHERE id = :s"),
            {"s": committed_show.show_id},
        )
        await c.execute(
            text(
                "UPDATE seats SET block_code='N.L', stand_name='North Pavilion', "
                "level='lower', row_label='E', seat_number=7 WHERE id = :s"
            ),
            {"s": committed_show.seat_ids[0]},
        )
    [booking_id] = await paid_order(api, committed_show, committed_show.seat_ids[:1])

    data = (await api.get(f"/bookings/{booking_id}")).json()

    match = data["match"]
    assert match["show_id"] == committed_show.show_id
    assert (match["name"], match["venue_name"]) == ("Main show", "Test venue")
    assert (match["home_team"], match["away_team"]) == ("MI", "CSK")
    assert match["starts_at"] and match["city"] is None
    [seat] = data["seats"]
    assert seat == {
        "booking_id": booking_id,
        "seat_id": committed_show.seat_ids[0],
        "seat_no": "S1",
        "tier": "gold",
        "block_code": "N.L",
        "stand_name": "North Pavilion",
        "level": "lower",
        "row_label": "E",
        "seat_number": 7,
    }


async def test_an_unpaid_direct_booking_shows_one_seat_and_no_total(
    api, committed_show: CommittedShow
):
    seats = committed_show.seat_ids[:2]
    made = await post_booking(api, committed_show, seats)
    booking_id = made.json()["bookings"][1]["id"]

    data = (await api.get(f"/bookings/{booking_id}")).json()

    assert data["payment_id"] is None
    assert [s["seat_id"] for s in data["seats"]] == seats[1:]
    assert data["total_paise"] is None
    assert data["qr_payload"] == booking_id
