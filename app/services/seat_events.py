"""Live seat updates: one Redis pub/sub channel per show.

Channel `show:{show_id}:seats`, message (JSON):

    {"type": "seats", "show_id": 1, "status": "held", "seat_ids": [4, 5]}

`status` is "held", "available" or "booked". It states what the seats are now,
so hearing a message twice does no harm. "booked" is final (there is no
cancellation yet): a client must never move a seat away from it, which also
covers messages that arrive out of order.

Pub/sub stores nothing. A client that was not listening gets a fresh snapshot
when it connects again.
"""

import json
import logging
from typing import Literal

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.repositories import holds as holds_repo
from app.repositories.seats import seat_states

logger = logging.getLogger("app.seat_events")

SeatEventStatus = Literal["held", "available", "booked"]

# A TTL that runs out sends no message, so holds are also noted here:
# member "{show_id}:{seat,seat}", score = when the hold ends (ms).
EXPIRIES_KEY = "holds:expiring"

# Forget an entry only if nobody has written a newer time for it since we read.
FORGET_LUA = """
local score = redis.call('ZSCORE', KEYS[1], ARGV[1])
if score and tonumber(score) == tonumber(ARGV[2]) then
  redis.call('ZREM', KEYS[1], ARGV[1])
end
"""


def channel(show_id: int) -> str:
    return f"show:{show_id}:seats"


async def publish(
    redis: Redis, show_id: int, status: SeatEventStatus, seat_ids: list[int]
) -> None:
    message = {
        "type": "seats",
        "show_id": show_id,
        "status": status,
        "seat_ids": list(seat_ids),
    }
    await redis.publish(channel(show_id), json.dumps(message))


async def announce_held(
    redis: Redis, show_id: int, seat_ids: list[int], expires_ms: int
) -> None:
    """Note when the hold ends and tell listeners. Never fails the hold."""
    try:
        member = f"{show_id}:{','.join(str(s) for s in seat_ids)}"
        await redis.zadd(EXPIRIES_KEY, {member: expires_ms})
        await publish(redis, show_id, "held", seat_ids)
    except (RedisError, OSError):
        logger.warning("could not publish held seats", exc_info=True)


async def announce_available(redis: Redis, show_id: int, seat_ids: list[int]) -> None:
    """Tell listeners these seats are free. Never fails the caller."""
    if not seat_ids:
        return
    try:
        await publish(redis, show_id, "available", seat_ids)
    except (RedisError, OSError):
        logger.warning("could not publish freed seats", exc_info=True)


async def announce_expired(
    sessions: async_sessionmaker[AsyncSession], redis: Redis, *, limit: int = 100
) -> None:
    """Publish "available" for holds that ran out.

    A seat that was booked, or is held again, is left out. An entry is forgotten
    only after its publish, so a Redis error means it is tried again.
    """
    seconds, microseconds = await redis.time()
    now_ms = seconds * 1000 + microseconds // 1000
    # "(" = strictly before now: a seat key can still exist at its last ms.
    due = await redis.zrangebyscore(
        EXPIRIES_KEY, "-inf", f"({now_ms}", start=0, num=limit, withscores=True
    )
    for member, score in due:
        show, _, seats = member.decode().partition(":")
        show_id, ids = int(show), [int(s) for s in seats.split(",")]
        held = set(await holds_repo.held_seat_ids(redis, show_id, ids))
        async with sessions() as db:
            booked = set((await seat_states(db, show_id, ids)).booked)
        free = [s for s in ids if s not in held and s not in booked]
        if free:
            await publish(redis, show_id, "available", free)
        await redis.eval(FORGET_LUA, 1, EXPIRIES_KEY, member, int(score))
