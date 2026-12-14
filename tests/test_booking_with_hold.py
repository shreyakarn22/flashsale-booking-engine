"""POST /bookings and holds: the optional hold_token, and the direct path."""

import logging

import httpx
from redis.asyncio import Redis

from app.repositories.holds import seat_key, token_key, user_key
from tests.conftest import CommittedShow, build_api, warm_pool
from tests.hold_utils import (
    book_in_postgres,
    booking_count,
    eventually,
    post_booking,
    post_hold,
    run_together,
)


async def hold(api, w, seats, user="alice") -> str:
    resp = await post_hold(api, w, seats, user)
    assert resp.status_code == 201
    return resp.json()["token"]


# --- the direct path (no token) refuses held seats --------------------------


async def test_a_direct_booking_of_a_held_seat_is_409_seat_held(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    s = w.seat_ids
    await hold(api, w, [s[1]])

    resp = await post_booking(api, w, [s[0], s[1]], "bob")

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "seat_held"
    assert resp.json()["error"]["details"] == {"seat_ids": [s[1]]}
    assert await booking_count(w) == 0


async def test_a_direct_booking_of_a_free_seat_still_works(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    token = await hold(api, w, [w.seat_ids[1]])
    await api.delete(f"/holds/{token}")

    resp = await post_booking(api, w, [w.seat_ids[0], w.seat_ids[1]], "bob")

    assert resp.status_code == 201
    assert await booking_count(w) == 2


# --- booking with a token ---------------------------------------------------


async def test_a_valid_token_books_and_consumes_the_hold(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    token = await hold(api, w, w.seat_ids[:2])

    resp = await post_booking(api, w, w.seat_ids[:2], "alice", token)

    assert resp.status_code == 201
    assert await booking_count(w) == 2
    assert await redis_client.exists(token_key(token)) == 0
    assert await redis_client.exists(user_key(w.show_id, "alice")) == 0
    for seat in w.seat_ids[:2]:
        assert await redis_client.exists(seat_key(w.show_id, seat)) == 0
    seats = (await api.get(f"/shows/{w.show_id}/seats")).json()["seats"]
    assert [s["status"] for s in seats[:3]] == ["booked", "booked", "available"]


async def test_an_unknown_token_is_410_hold_expired(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show

    resp = await post_booking(api, w, [w.seat_ids[0]], "alice", "no-such-token")

    assert resp.status_code == 410
    assert resp.json()["error"]["code"] == "hold_expired"
    assert await booking_count(w) == 0


async def test_an_expired_token_is_410_hold_expired(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client, hold_ttl_seconds=1.0) as client:
        token = await hold(client, w, [w.seat_ids[0]])
        await eventually(lambda: _missing(redis_client, token_key(token)))

        resp = await post_booking(client, w, [w.seat_ids[0]], "alice", token)

    assert resp.status_code == 410
    assert resp.json()["error"]["code"] == "hold_expired"
    assert await booking_count(w) == 0


async def _missing(redis: Redis, key: str) -> bool:
    return await redis.exists(key) == 0


async def test_somebody_elses_token_is_403_and_leaves_the_hold_alone(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    token = await hold(api, w, [w.seat_ids[0]], "alice")

    resp = await post_booking(api, w, [w.seat_ids[0]], "mallory", token)

    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "hold_mismatch"
    assert await booking_count(w) == 0
    assert await redis_client.exists(token_key(token)) == 1


async def test_a_token_for_other_seats_is_403(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    s = w.seat_ids
    token = await hold(api, w, [s[0], s[1]])

    for wrong in ([s[0]], [s[0], s[1], s[2]], [s[0], s[2]]):
        resp = await post_booking(api, w, wrong, "alice", token)
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "hold_mismatch"

    assert await booking_count(w) == 0
    assert await redis_client.exists(token_key(token)) == 1


async def test_a_seat_key_taken_over_by_another_token_is_410(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    token = await hold(api, w, w.seat_ids[:2])
    await redis_client.set(seat_key(w.show_id, w.seat_ids[1]), "someone-else")

    resp = await post_booking(api, w, w.seat_ids[:2], "alice", token)

    assert resp.status_code == 410
    assert await booking_count(w) == 0


async def test_a_replay_after_the_hold_was_consumed_returns_the_same_201(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    token = await hold(api, w, [w.seat_ids[0]])
    first = await post_booking(api, w, [w.seat_ids[0]], "alice", token, key="b1")
    again = await post_booking(api, w, [w.seat_ids[0]], "alice", token, key="b1")

    assert first.status_code == again.status_code == 201
    assert first.content == again.content
    assert await booking_count(w) == 1


async def test_a_booking_that_fails_in_postgres_does_not_consume_the_hold(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    token = await hold(api, w, [w.seat_ids[0]])
    await book_in_postgres(w, w.seat_ids[0])  # a booking the hold never knew about

    resp = await post_booking(api, w, [w.seat_ids[0]], "alice", token)

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "seat_already_booked"
    assert await redis_client.exists(token_key(token)) == 1  # consumed only on commit


async def test_a_redis_failure_while_consuming_does_not_undo_the_booking(
    api: httpx.AsyncClient, committed_show: CommittedShow, monkeypatch, caplog
):
    import app.api.bookings as route

    w = committed_show
    token = await hold(api, w, [w.seat_ids[0]])

    async def broken_release(*args, **kwargs):
        raise ConnectionError("redis went away")

    monkeypatch.setattr(route.holds_repo, "release", broken_release)
    with caplog.at_level(logging.WARNING):
        resp = await post_booking(api, w, [w.seat_ids[0]], "alice", token)

    assert resp.status_code == 201
    assert await booking_count(w) == 1
    assert "could not consume hold" in caplog.text


# --- the unique constraint is the last guard --------------------------------


async def test_after_flushall_two_bookings_of_one_seat_still_have_one_winner(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client) as client:
        await hold(client, w, [w.seat_ids[0]], "alice")
        await redis_client.flushall()  # Redis "restarts" and forgets every hold
        await warm_pool(w.engine, 10)

        responses = await run_together(
            [
                lambda u=u: post_booking(client, w, [w.seat_ids[0]], u)
                for u in ("bob", "carol")
            ]
        )

    assert sorted(r.status_code for r in responses) == [201, 409]
    assert await booking_count(w) == 1
