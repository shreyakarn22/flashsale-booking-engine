"""The admitter: lets `per_second` users per show out of the waiting room.

Celery Beat runs `tick` once a second (app/workers/tasks.py). Two workers, or a
late task, may run it at once, so each tick first takes a short Redis lock
(SET NX PX). The loser skips its tick, which keeps the rate at `per_second`
however many workers there are.
"""

from redis.asyncio import Redis

from app.services import waiting_room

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
