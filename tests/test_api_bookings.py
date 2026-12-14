"""5b: POST /bookings, its error paths and the idempotency rules."""

import asyncio

import httpx
import pytest
from sqlalchemy import text

from tests.conftest import CommittedShow, build_api

URL = "/bookings"


def body(world: CommittedShow, seats: list[int], user: str = "alice") -> dict:
    return {"show_id": world.show_id, "seat_ids": seats, "user_id": user}


def key(value: str = "key-1") -> dict[str, str]:
    return {"Idempotency-Key": value}


async def scalar(world: CommittedShow, sql: str, **params):
    async with world.engine.connect() as c:
        return (await c.execute(text(sql), params)).scalar_one()


async def booking_count(world: CommittedShow) -> int:
    return await scalar(
        world, "SELECT count(*) FROM bookings WHERE show_id = :s", s=world.show_id
    )


# --- the happy path ---------------------------------------------------------


async def test_post_books_the_seats_and_returns_201(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    seats = committed_show.seat_ids[:2]

    resp = await api.post(URL, json=body(committed_show, seats), headers=key())

    assert resp.status_code == 201
    data = resp.json()
    assert data["show_id"] == committed_show.show_id
    assert data["user_id"] == "alice"
    assert [b["seat_id"] for b in data["bookings"]] == seats
    assert await booking_count(committed_show) == 2
    # The returned ids are real rows: GET /bookings/{id} finds them.
    got = await api.get(f"/bookings/{data['bookings'][0]['id']}")
    assert got.status_code == 200
    assert got.json()["seat_id"] == seats[0]


async def test_booked_seat_shows_up_in_the_seat_map(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    seat = committed_show.seat_ids[0]
    await api.post(URL, json=body(committed_show, [seat]), headers=key())

    seats = (await api.get(f"/shows/{committed_show.show_id}/seats")).json()["seats"]

    assert {s["id"]: s["status"] for s in seats}[seat] == "booked"


# --- errors -----------------------------------------------------------------


async def test_already_booked_seat_is_409_with_the_seat_ids(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    taken, free = committed_show.seat_ids[0], committed_show.seat_ids[1]
    first = await api.post(
        URL, json=body(committed_show, [taken], "alice"), headers=key("a")
    )
    assert first.status_code == 201

    resp = await api.post(
        URL, json=body(committed_show, [free, taken], "bob"), headers=key("b")
    )

    assert resp.status_code == 409
    error = resp.json()["error"]
    assert error["code"] == "seat_already_booked"
    assert error["details"] == {"seat_ids": [taken]}
    assert error["request_id"]


async def test_a_409_books_nothing_and_stores_no_key(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    taken, free = committed_show.seat_ids[0], committed_show.seat_ids[1]
    await api.post(URL, json=body(committed_show, [taken], "alice"), headers=key("a"))

    resp = await api.post(
        URL, json=body(committed_show, [free, taken], "bob"), headers=key("b")
    )

    assert resp.status_code == 409
    assert await booking_count(committed_show) == 1  # only alice's
    seats = (await api.get(f"/shows/{committed_show.show_id}/seats")).json()["seats"]
    assert {s["id"]: s["status"] for s in seats}[free] == "available"
    stored = await scalar(
        committed_show,
        "SELECT count(*) FROM idempotency_keys WHERE user_id = 'bob'",
    )
    assert stored == 0


async def test_a_failed_request_is_not_cached_so_a_retry_can_succeed(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    seat = committed_show.seat_ids[0]
    await api.post(URL, json=body(committed_show, [seat], "alice"), headers=key("a"))
    request = body(committed_show, [seat], "bob")
    assert (await api.post(URL, json=request, headers=key("b"))).status_code == 409

    # The seat becomes free (there is no cancel endpoint yet, so use SQL).
    async with committed_show.engine.begin() as c:
        await c.execute(
            text("DELETE FROM bookings WHERE show_id = :s"),
            {"s": committed_show.show_id},
        )
    retry = await api.post(URL, json=request, headers=key("b"))

    assert retry.status_code == 201  # not the cached 409


async def test_seat_of_another_show_is_404(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    other = committed_show.other_show_seat_id

    resp = await api.post(URL, json=body(committed_show, [other]), headers=key())

    assert resp.status_code == 404
    error = resp.json()["error"]
    assert error["code"] == "seat_not_found"
    assert error["details"] == {"seat_ids": [other]}


async def test_unknown_show_is_404(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    request = {"show_id": 999999999, "seat_ids": [1], "user_id": "alice"}

    resp = await api.post(URL, json=request, headers=key())

    assert resp.status_code == 404


async def test_a_404_stores_no_key(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    other = committed_show.other_show_seat_id
    await api.post(URL, json=body(committed_show, [other], "bob"), headers=key("k"))

    assert (
        await scalar(
            committed_show,
            "SELECT count(*) FROM idempotency_keys WHERE user_id = 'bob'",
        )
        == 0
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"seat_ids": []},
        {"seat_ids": [1, 2, 3, 4, 5, 6, 7]},
        {"seat_ids": [5, 5]},
        {"seat_ids": ["x"]},
        {"seat_ids": [0]},
        {"seat_ids": [2**63]},
        {"seat_ids": "5"},
        {"show_id": 0},
        {"show_id": "abc"},
        {"user_id": ""},
        {"user_id": 7},
        {"user_id": "a\u0000b"},  # Postgres text cannot hold NUL
        {"user_id": "u" * 129},
    ],
)
async def test_a_bad_body_is_422(
    api: httpx.AsyncClient, committed_show: CommittedShow, bad: dict
):
    request = {**body(committed_show, [committed_show.seat_ids[0]]), **bad}

    resp = await api.post(URL, json=request, headers=key())

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
    assert await booking_count(committed_show) == 0


@pytest.mark.parametrize("missing", ["show_id", "seat_ids", "user_id"])
async def test_a_missing_body_field_is_422(
    api: httpx.AsyncClient, committed_show: CommittedShow, missing: str
):
    request = body(committed_show, [committed_show.seat_ids[0]])
    del request[missing]

    resp = await api.post(URL, json=request, headers=key())

    assert resp.status_code == 422


async def test_six_seats_are_allowed(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    resp = await api.post(
        URL, json=body(committed_show, committed_show.seat_ids[:6]), headers=key()
    )

    assert resp.status_code == 201
    assert len(resp.json()["bookings"]) == 6


async def test_missing_idempotency_key_is_422(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    request = body(committed_show, [committed_show.seat_ids[0]])

    resp = await api.post(URL, json=request)

    assert resp.status_code == 422
    details = resp.json()["error"]["details"]
    assert any("idempotency-key" in [str(p).lower() for p in d["loc"]] for d in details)
    assert await booking_count(committed_show) == 0


@pytest.mark.parametrize("bad_key", ["", "k" * 256])
async def test_an_empty_or_oversized_idempotency_key_is_422(
    api: httpx.AsyncClient, committed_show: CommittedShow, bad_key: str
):
    request = body(committed_show, [committed_show.seat_ids[0]])

    resp = await api.post(URL, json=request, headers=key(bad_key))

    assert resp.status_code == 422
    assert await booking_count(committed_show) == 0


# --- idempotency ------------------------------------------------------------


async def test_same_key_and_body_replays_the_original_response_byte_for_byte(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    request = body(committed_show, committed_show.seat_ids[:2])

    first = await api.post(URL, json=request, headers=key())
    second = await api.post(URL, json=request, headers=key())

    assert first.status_code == second.status_code == 201
    assert second.content == first.content  # the exact same bytes
    assert second.headers["content-type"] == first.headers["content-type"]
    assert await booking_count(committed_show) == 2  # no second booking


async def test_replay_ignores_the_order_of_the_seat_ids(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    a, b = committed_show.seat_ids[:2]

    first = await api.post(URL, json=body(committed_show, [a, b]), headers=key())
    second = await api.post(URL, json=body(committed_show, [b, a]), headers=key())

    assert second.status_code == 201
    assert second.content == first.content


async def test_replay_still_works_after_the_seat_is_booked_by_someone_else_later(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    # The original answer is a stored fact, not recomputed.
    request = body(committed_show, [committed_show.seat_ids[0]])
    first = await api.post(URL, json=request, headers=key())

    again = await api.post(URL, json=request, headers=key())
    other = await api.post(
        URL,
        json=body(committed_show, [committed_show.seat_ids[0]], "bob"),
        headers=key("other"),
    )

    assert again.content == first.content
    assert other.status_code == 409


async def test_same_key_with_a_different_body_is_422_and_books_nothing_more(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    s0, s1 = committed_show.seat_ids[:2]
    await api.post(URL, json=body(committed_show, [s0]), headers=key())

    resp = await api.post(URL, json=body(committed_show, [s1]), headers=key())

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "idempotency_key_reused"
    assert await booking_count(committed_show) == 1


async def test_same_key_from_two_users_makes_two_independent_bookings(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    s0, s1 = committed_show.seat_ids[:2]

    a = await api.post(URL, json=body(committed_show, [s0], "alice"), headers=key())
    b = await api.post(URL, json=body(committed_show, [s1], "bob"), headers=key())

    assert a.status_code == b.status_code == 201
    assert a.json()["bookings"][0]["id"] != b.json()["bookings"][0]["id"]
    assert await booking_count(committed_show) == 2


async def test_same_key_sent_10_times_at_once_books_once_with_identical_responses(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    request = body(committed_show, committed_show.seat_ids[:2])

    responses = await asyncio.gather(
        *(api.post(URL, json=request, headers=key("same")) for _ in range(10))
    )

    assert {r.status_code for r in responses} == {201}
    assert len({r.content for r in responses}) == 1
    assert await booking_count(committed_show) == 2


@pytest.mark.parametrize("strategy", ["pessimistic", "optimistic"])
async def test_the_configured_strategy_is_used(
    committed_show: CommittedShow, strategy: str, monkeypatch, redis_client
):
    used: list[str | None] = []
    import app.services.idempotent_booking as service
    from app.services.booking import book_seats as real

    async def spy(db, **kwargs):
        used.append(kwargs.get("strategy"))
        return await real(db, **kwargs)

    monkeypatch.setattr(service, "book_seats", spy)
    async with build_api(committed_show, strategy, redis=redis_client) as client:
        resp = await client.post(
            URL, json=body(committed_show, [committed_show.seat_ids[0]]), headers=key()
        )

    assert resp.status_code == 201
    assert used == [strategy]
