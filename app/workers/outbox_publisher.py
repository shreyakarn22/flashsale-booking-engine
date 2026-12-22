"""Publish outbox rows to Redis pub/sub.

At least once: a row is marked published in the same transaction that claimed
it, after the publish. A crash in between rolls the mark back, so the row is
sent again. Listeners must cope with duplicates (see seat_events).

`FOR UPDATE SKIP LOCKED` lets several workers run this at the same time: each
takes rows nobody else holds and never waits.
"""

import logging
from collections.abc import Awaitable, Callable

from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.repositories import outbox as repo
from app.services import seat_events

logger = logging.getLogger("app.outbox")

MAX_BACKOFF_SECONDS = 60.0
# These say nothing about the event: Redis itself is unreachable.
REDIS_DOWN = (RedisConnectionError, RedisTimeoutError, OSError)

Publish = Callable[[Redis, int, seat_events.SeatEventStatus, list[int]], Awaitable]


async def publish_batch(
    sessions: async_sessionmaker[AsyncSession],
    redis: Redis,
    *,
    batch_size: int,
    max_attempts: int,
    backoff_seconds: float,
    publish: Publish = seat_events.publish,
) -> int:
    """Publish up to `batch_size` due events, oldest first. Returns how many.

    An event that fails waits twice as long after each try and is dead-lettered
    after `max_attempts`. If Redis is down the batch stops and no try is
    counted, so an outage cannot dead-letter good events.
    """
    sent = 0
    async with sessions() as db:
        for event in await repo.claim_batch(db, batch_size):
            try:
                if event.event_type != "booking.confirmed":
                    raise ValueError(f"unknown event type: {event.event_type}")
                await publish(
                    redis,
                    int(event.payload["show_id"]),
                    "booked",
                    event.payload["seat_ids"],
                )
            except REDIS_DOWN:
                logger.warning("redis unavailable, will retry", exc_info=True)
                break
            except Exception as exc:
                attempts = event.attempts + 1
                dead = attempts >= max_attempts
                delay = min(backoff_seconds * 2 ** (attempts - 1), MAX_BACKOFF_SECONDS)
                await repo.mark_failed(
                    db,
                    event.id,
                    attempts=attempts,
                    error=repr(exc),
                    retry_in=None if dead else delay,
                )
                logger.log(
                    logging.ERROR if dead else logging.WARNING,
                    "outbox event dead-lettered" if dead else "outbox publish failed",
                    extra={"outbox_id": event.id, "attempts": attempts},
                )
            else:
                await repo.mark_published(db, event.id)
                sent += 1
        await db.commit()
    return sent
