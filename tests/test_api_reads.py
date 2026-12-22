"""5a: the three read endpoints, through the real ASGI app on real Postgres."""

import uuid

import httpx
from sqlalchemy import event, text

from tests.conftest import CommittedShow


async def book_directly(world: CommittedShow, seat_id: int, user: str = "u1") -> str:
    async with world.engine.begin() as c:
        return str(
            (
                await c.execute(
                    text(
                        "INSERT INTO bookings (show_id, seat_id, user_id) "
                        "VALUES (:s, :seat, :u) RETURNING id"
                    ),
                    {"s": world.show_id, "seat": seat_id, "u": user},
                )
            ).scalar_one()
        )


def find(shows: list[dict], show_id: int) -> dict:
    return next(s for s in shows if s["id"] == show_id)


# --- GET /shows -------------------------------------------------------------


async def test_list_shows_has_the_documented_fields(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    resp = await api.get("/shows")

    assert resp.status_code == 200
    show = find(resp.json(), committed_show.show_id)
    # Block C0 added fields (see test_matches_api.py); the original ones stay.
    assert {
        "id",
        "name",
        "venue_name",
        "starts_at",
        "seats_total",
        "seats_available",
    } <= set(show)
    assert show["name"] == "Main show"
    assert show["venue_name"] == "Test venue"
    assert show["seats_total"] == 20
    assert show["seats_available"] == 20
    assert show["starts_at"].endswith(("Z", "+00:00"))  # UTC


async def test_list_shows_counts_booked_seats_per_show(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    await book_directly(committed_show, committed_show.seat_ids[0])
    await book_directly(committed_show, committed_show.seat_ids[1])

    shows = (await api.get("/shows")).json()

    main = find(shows, committed_show.show_id)
    assert (main["seats_total"], main["seats_available"]) == (20, 18)
    # The other show (1 seat) is not affected by bookings in the first one.
    others = [s for s in shows if s["name"] == "Other show"]
    assert others and others[0]["seats_total"] == 1
    assert others[0]["seats_available"] == 1


async def test_list_shows_runs_one_query(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    statements: list[str] = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    sync_engine = committed_show.engine.sync_engine
    event.listen(sync_engine, "before_cursor_execute", record)
    try:
        resp = await api.get("/shows")
    finally:
        event.remove(sync_engine, "before_cursor_execute", record)

    assert resp.status_code == 200
    assert len(statements) == 1, statements  # no N+1


# --- GET /shows/{show_id}/seats ---------------------------------------------


async def test_seat_map_shape_and_order(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    resp = await api.get(f"/shows/{committed_show.show_id}/seats")

    assert resp.status_code == 200
    assert resp.json()["holds_known"] is True
    seats = resp.json()["seats"]
    assert [s["id"] for s in seats] == committed_show.seat_ids
    # Block C0 added fields (see test_matches_api.py); the original ones stay.
    assert {"id", "seat_no", "tier", "price_paise", "status"} <= set(seats[0])
    assert seats[0]["tier"] == "gold"
    assert seats[0]["price_paise"] == 250000
    assert {s["status"] for s in seats} == {"available"}


async def test_seat_map_marks_booked_seats(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    taken = committed_show.seat_ids[3]
    await book_directly(committed_show, taken)

    seats = (await api.get(f"/shows/{committed_show.show_id}/seats")).json()["seats"]

    status = {s["id"]: s["status"] for s in seats}
    assert status[taken] == "booked"
    assert list(status.values()).count("booked") == 1
    assert list(status.values()).count("available") == 19


async def test_seat_map_of_unknown_show_is_404_in_the_error_shape(
    api: httpx.AsyncClient,
):
    resp = await api.get("/shows/999999999/seats")

    assert resp.status_code == 404
    error = resp.json()["error"]
    assert error["code"] == "show_not_found"
    assert error["request_id"]


async def test_seat_map_with_a_non_numeric_show_id_is_422(api: httpx.AsyncClient):
    resp = await api.get("/shows/abc/seats")

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


# --- GET /bookings/{booking_id} ---------------------------------------------


async def test_get_booking_returns_the_row(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    seat = committed_show.seat_ids[0]
    booking_id = await book_directly(committed_show, seat, user="alice")

    resp = await api.get(f"/bookings/{booking_id}")

    assert resp.status_code == 200
    assert (
        resp.json().items()
        >= {
            "id": booking_id,
            "show_id": committed_show.show_id,
            "seat_id": seat,
            "user_id": "alice",
            "status": "confirmed",
            "payment_id": None,
        }.items()
    )


async def test_get_unknown_booking_is_404(api: httpx.AsyncClient):
    resp = await api.get(f"/bookings/{uuid.uuid4()}")

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "booking_not_found"


async def test_get_booking_with_a_malformed_id_is_422(api: httpx.AsyncClient):
    resp = await api.get("/bookings/not-a-uuid")

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
