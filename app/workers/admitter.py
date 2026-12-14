"""The admitter: lets `per_second` users per show out of the waiting room.

It runs as an asyncio task in the app lifespan for now; the same `tick` moves
to a Celery Beat task next block. Several processes may run it at once, so each
tick first takes a short Redis lock (SET NX PX). The loser skips its tick, which
keeps the rate at `per_second` however many processes there are.
"""

import asyncio
import logging

from redis.asyncio import Redis

from app.services import waiting_room

logger = logging.getLogger("app.admitter")

LOCK_KEY = "admitter:lock"
DEFAULT_LOCK_MS = 900  # a little under the 1 s interval


async def tick(
    redis: Redis,
    *,
    per_second: int,
    admit_ttl_seconds: float,
    lock_ms: int = DEFAULT_LOCK_MS,
) -> dict[int, list[str]] | None:
    """Admit up to `per_second` users in every show with a queue.

    Returns {show_id: admitted users}, or None if another process holds the lock.
    """
    if not await redis.set(LOCK_KEY, "1", nx=True, px=lock_ms):
        return None
    admitted: dict[int, list[str]] = {}
    ttl_ms = round(admit_ttl_seconds * 1000)
    for raw in await redis.smembers(waiting_room.ACTIVE_SHOWS_KEY):
        show_id = int(raw)
        users = await waiting_room.admit_next(redis, show_id, per_second, ttl_ms)
        if users:
            admitted[show_id] = users
    return admitted


async def run_admitter(
    redis: Redis,
    *,
    per_second: int,
    admit_ttl_seconds: float,
    interval: float = 1.0,
) -> None:
    """Tick forever. A Redis error is logged and the loop carries on."""
    lock_ms = max(1, int(interval * 900))
    while True:
        try:
            await tick(
                redis,
                per_second=per_second,
                admit_ttl_seconds=admit_ttl_seconds,
                lock_ms=lock_ms,
            )
        except Exception:
            logger.warning("admitter tick failed", exc_info=True)
        await asyncio.sleep(interval)
