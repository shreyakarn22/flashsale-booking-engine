"""Seat change messages: holds publish directly, bookings go through the outbox."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services import seat_events
from tests.conftest import CommittedShow, build_api
from tests.hold_utils import (
    book_in_postgres,
    eventually,
    fresh_key,
    post_booking,
    post_hold,
)
from tests.payment_utils import SECRET, outbox_rows, send_event, start_payment


@pytest.fixture
async def api(
    committed_show: CommittedShow, redis_client: Redis
) -> AsyncIterator[httpx.AsyncClient]:
    async with build_api(
        committed_show, redis=redis_client, webhook_secret=SECRET
    ) as c:
        yield c


@pytest.fixture
async def heard(committed_show: CommittedShow, redis_client: Redis) -> AsyncIterator:
    """Call it to get the (status, seat_ids) published since the last call."""
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(seat_events.channel(committed_show.show_id))
    await pubsub.get_message(timeout=1)

    async def read() -> list[tuple[str, list[int]]]:
        messages = []
        while message := await pubsub.get_message(timeout=0.3):
            data = json.loads(message["data"])
            assert data["show_id"] == committed_show.show_id
            messages.append((data["status"], data["seat_ids"]))
        return messages

    yield read
    await pubsub.aclose()


def sweep(w: CommittedShow, redis: Redis):
    sessions = async_sessionmaker(w.engine, expire_on_commit=False)
    return seat_events.announce_expired(sessions, redis)


async def test_a_hold_publishes_held_once(api, committed_show, heard):
    seats = committed_show.seat_ids[:2]
    key = fresh_key()

    await post_hold(api, committed_show, seats, key=key)
    assert await heard() == [("held", seats)]

    await post_hold(api, committed_show, seats, key=key)  # a replay
    await post_hold(api, committed_show, seats, "u2")  # refused: taken
    assert await heard() == []


async def test_releasing_a_hold_publishes_available_once(api, committed_show, heard):
    seats = committed_show.seat_ids[:2]
    token = (await post_hold(api, committed_show, seats)).json()["token"]
    await heard()

    assert (await api.delete(f"/holds/{token}")).status_code == 204
    assert await heard() == [("available", seats)]

    await api.delete(f"/holds/{token}")
    assert await heard() == []


async def test_a_failed_publish_does_not_fail_the_hold(
    api, committed_show, monkeypatch, caplog
):
    async def broken(*args, **kwargs):
        raise RedisConnectionError("gone")

    monkeypatch.setattr(seat_events, "publish", broken)

    resp = await post_hold(api, committed_show, committed_show.seat_ids[:1])

    assert resp.status_code == 201
    assert "could not publish" in caplog.text


@pytest.mark.parametrize("with_hold", [True, False])
async def test_a_direct_booking_writes_one_outbox_row_and_publishes_nothing_itself(
    api, committed_show, heard, with_hold
):
    seats = committed_show.seat_ids[:2]
    token = None
    if with_hold:
        token = (await post_hold(api, committed_show, seats)).json()["token"]
        await heard()
    key = fresh_key()

    for _ in range(2):  # the second is a replay
        resp = await post_booking(api, committed_show, seats, hold_token=token, key=key)
        assert resp.status_code == 201

    # Consuming the hold must not say "available": the seats are booked.
    assert await heard() == []
    [event] = await outbox_rows(committed_show)
    assert event.event_type == "booking.confirmed"
    assert event.payload["show_id"] == committed_show.show_id
    assert event.payload["seat_ids"] == seats


async def test_a_refund_frees_only_the_seats_nobody_took(api, committed_show, heard):
    seats = committed_show.seat_ids[:2]
    started, _, _ = await start_payment(api, committed_show, seats)
    await book_in_postgres(committed_show, seats[1], user="someone-else")
    await heard()

    await send_event(api, started["gateway_session_id"], "succeeded")

    assert await heard() == [("available", [seats[0]])]


# --- expiry ------------------------------------------------------------------


@pytest.fixture
async def short_api(
    committed_show: CommittedShow, redis_client: Redis
) -> AsyncIterator[httpx.AsyncClient]:
    async with build_api(committed_show, redis=redis_client, hold_ttl_seconds=1.0) as c:
        yield c


async def expired(redis: Redis, *seat_keys: str) -> None:
    async def gone() -> bool:
        return await redis.exists(*seat_keys) == 0

    await eventually(gone)


async def test_an_expired_hold_publishes_available_once(
    short_api, committed_show, redis_client, heard
):
    w = committed_show
    seats = w.seat_ids[:2]
    await post_hold(short_api, w, seats)
    await heard()

    await sweep(w, redis_client)
    assert await heard() == []  # still held

    await expired(redis_client, *(f"hold:{w.show_id}:seat:{s}" for s in seats))
    await sweep(w, redis_client)
    assert await heard() == [("available", seats)]

    await sweep(w, redis_client)
    assert await heard() == []


async def test_expiry_skips_seats_booked_or_held_again(
    short_api, committed_show, redis_client, heard
):
    w = committed_show
    seats = w.seat_ids[:3]
    await post_hold(short_api, w, seats)
    await expired(redis_client, *(f"hold:{w.show_id}:seat:{s}" for s in seats))
    await book_in_postgres(w, seats[0])
    await redis_client.set(f"hold:{w.show_id}:seat:{seats[1]}", "someone-else")
    await heard()

    await sweep(w, redis_client)

    assert await heard() == [("available", [seats[2]])]
