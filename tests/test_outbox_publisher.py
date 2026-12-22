"""The outbox publisher: nothing is lost, duplicates are tolerated."""

import asyncio
import json
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.repositories import outbox as outbox_repo
from app.services import seat_events
from app.workers.outbox_publisher import publish_batch
from tests.conftest import CommittedShow

SHOW = 41


@pytest.fixture
def sessions(committed_show: CommittedShow) -> async_sessionmaker:
    return async_sessionmaker(committed_show.engine, expire_on_commit=False)


@pytest.fixture
async def heard(redis_client: Redis) -> AsyncIterator:
    """Subscribe to the show's channel; call it to read what arrived."""
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(seat_events.channel(SHOW))
    await pubsub.get_message(timeout=1)  # the subscribe confirmation

    async def read() -> list[dict]:
        messages = []
        while message := await pubsub.get_message(timeout=0.3):
            messages.append(json.loads(message["data"]))
        return messages

    yield read
    await pubsub.aclose()


async def add(sessions, seat_id: int, event_type: str = "booking.confirmed") -> None:
    async with sessions() as db:
        await outbox_repo.add_event(
            db,
            aggregate="booking",
            event_type=event_type,
            payload={"show_id": SHOW, "seat_ids": [seat_id]},
        )
        await db.commit()


async def rows(sessions) -> list:
    async with sessions() as db:
        result = await db.execute(
            text(
                "SELECT attempts, last_error, published_at, dead_lettered_at, "
                "next_attempt_at > now() AS waiting FROM outbox ORDER BY id"
            )
        )
        return list(result)


async def make_due(sessions) -> None:
    async with sessions() as db:
        await db.execute(text("UPDATE outbox SET next_attempt_at = now()"))
        await db.commit()


def publisher(sessions, redis, **overrides):
    options = {"batch_size": 100, "max_attempts": 3, "backoff_seconds": 30.0}
    return publish_batch(sessions, redis, **{**options, **overrides})


async def test_publishes_in_order_and_marks_the_rows(sessions, redis_client, heard):
    await add(sessions, 1)
    await add(sessions, 2)

    assert await publisher(sessions, redis_client) == 2

    assert await heard() == [
        {"type": "seats", "show_id": SHOW, "status": "booked", "seat_ids": [1]},
        {"type": "seats", "show_id": SHOW, "status": "booked", "seat_ids": [2]},
    ]
    assert all(r.published_at is not None for r in await rows(sessions))
    assert await publisher(sessions, redis_client) == 0  # nothing twice


async def test_a_crash_before_the_commit_republishes(sessions, redis_client, heard):
    await add(sessions, 1)

    async def publish_then_die(redis, show_id, status, seat_ids):
        await seat_events.publish(redis, show_id, status, seat_ids)
        raise asyncio.CancelledError  # the worker is killed

    with pytest.raises(asyncio.CancelledError):
        await publisher(sessions, redis_client, publish=publish_then_die)
    assert (await rows(sessions))[0].published_at is None

    assert await publisher(sessions, redis_client) == 1

    assert len(await heard()) == 2  # a duplicate, never a loss


async def test_redis_down_loses_nothing_and_counts_no_attempt(sessions):
    await add(sessions, 1)
    dead = Redis.from_url("redis://127.0.0.1:1/0")

    for _ in range(5):  # more than max_attempts
        assert await publisher(sessions, dead) == 0
    await dead.aclose()

    [row] = await rows(sessions)
    assert (row.attempts, row.published_at, row.dead_lettered_at) == (0, None, None)


async def test_a_bad_event_backs_off_and_does_not_block_the_others(
    sessions, redis_client, heard
):
    await add(sessions, 1, event_type="nobody.knows")
    await add(sessions, 2)

    assert await publisher(sessions, redis_client) == 1

    bad, good = await rows(sessions)
    assert (bad.attempts, bad.published_at, bad.waiting) == (1, None, True)
    assert "nobody.knows" in bad.last_error
    assert good.published_at is not None
    assert await publisher(sessions, redis_client) == 0  # still backing off
    assert (await rows(sessions))[0].attempts == 1


async def test_the_backoff_doubles(sessions, redis_client):
    await add(sessions, 1, event_type="nobody.knows")
    waits = []
    for _ in range(2):
        await publisher(sessions, redis_client, max_attempts=10)
        async with sessions() as db:
            waits.append(
                (
                    await db.execute(
                        text(
                            "SELECT extract(epoch FROM next_attempt_at - now()) "
                            "FROM outbox"
                        )
                    )
                ).scalar_one()
            )
        await make_due(sessions)

    assert 25 < waits[0] <= 30
    assert 55 < waits[1] <= 60


async def test_dead_letter_after_max_attempts(sessions, redis_client):
    await add(sessions, 1, event_type="nobody.knows")

    for expected in (1, 2):
        await publisher(sessions, redis_client)
        [row] = await rows(sessions)
        assert (row.attempts, row.dead_lettered_at) == (expected, None)
        await make_due(sessions)

    await publisher(sessions, redis_client)
    [row] = await rows(sessions)
    assert row.attempts == 3
    assert row.dead_lettered_at is not None
    assert row.published_at is None

    await make_due(sessions)
    await publisher(sessions, redis_client)
    assert (await rows(sessions))[0].attempts == 3  # never picked up again


async def test_two_publishers_share_the_work(sessions, redis_client, heard):
    for seat_id in (1, 2, 3, 4):
        await add(sessions, seat_id)
    claimed, release = asyncio.Event(), asyncio.Event()

    async def slow_publish(redis, show_id, status, seat_ids):
        claimed.set()
        await release.wait()
        await seat_events.publish(redis, show_id, status, seat_ids)

    first = asyncio.create_task(
        publisher(sessions, redis_client, batch_size=2, publish=slow_publish)
    )
    try:
        await asyncio.wait_for(claimed.wait(), 5)  # it holds rows 1 and 2
        # SKIP LOCKED: the second takes 3 and 4 without waiting for the first.
        second = await asyncio.wait_for(
            publisher(sessions, redis_client, batch_size=2), 5
        )
    finally:
        release.set()

    assert (second, await first) == (2, 2)
    assert sorted(m["seat_ids"][0] for m in await heard()) == [1, 2, 3, 4]
