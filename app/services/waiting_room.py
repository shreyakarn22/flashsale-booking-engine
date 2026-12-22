"""Waiting room: a Redis sorted set per show, first come first admitted.

  queue:{show}          zset  member user id, score = a running counter
  queue:{show}:seq      string, the counter (INCR inside the join script)
  queues:active         set of show ids that have a queue
  admitted:{show}:{user}  "1" with a TTL: this user may create holds

The score is a counter, not a clock: two users joining in the same millisecond
would tie on a timestamp, and ties sort by name, not by arrival.
"""

from dataclasses import dataclass
from typing import Literal

from redis.asyncio import Redis

ACTIVE_SHOWS_KEY = "queues:active"


def queue_key(show_id: int) -> str:
    return f"queue:{show_id}"


def admitted_key(show_id: int, user_id: str) -> str:
    return f"admitted:{show_id}:{user_id}"


# KEYS: 1 queue, 2 counter, 3 admitted key, 4 active set.  ARGV: 1 user, 2 show.
# Returns {1, 0} if already admitted, else {0, position}.
JOIN_LUA = """
if redis.call('EXISTS', KEYS[3]) == 1 then return {1, 0} end
if not redis.call('ZSCORE', KEYS[1], ARGV[1]) then
  local seq = redis.call('INCR', KEYS[2])
  redis.call('ZADD', KEYS[1], 'NX', seq, ARGV[1])
  redis.call('SADD', KEYS[4], ARGV[2])
end
return {0, redis.call('ZRANK', KEYS[1], ARGV[1]) + 1}
"""

# KEYS: 1 queue, 2 active set.  ARGV: 1 n, 2 ttl ms, 3 show.  Returns the users.
ADMIT_LUA = """
local popped = redis.call('ZPOPMIN', KEYS[1], ARGV[1])
local users = {}
for i = 1, #popped, 2 do
  users[#users + 1] = popped[i]
  redis.call('SET', 'admitted:' .. ARGV[3] .. ':' .. popped[i], '1', 'PX', ARGV[2])
end
if redis.call('ZCARD', KEYS[1]) == 0 then redis.call('SREM', KEYS[2], ARGV[3]) end
return users
"""


@dataclass(frozen=True)
class QueueStatus:
    status: Literal["waiting", "admitted"]
    position: int | None
    admitted_until_ms: int | None = None  # when the admission key expires


async def _admitted_status(
    redis: Redis, show_id: int, user_id: str
) -> QueueStatus | None:
    """One command answers both: admitted (the key exists) and until when."""
    expires_ms = await redis.pexpiretime(admitted_key(show_id, user_id))
    if expires_ms == -2:  # no such key
        return None
    return QueueStatus("admitted", None, expires_ms if expires_ms >= 0 else None)


async def is_admitted(redis: Redis, show_id: int, user_id: str) -> bool:
    return await redis.exists(admitted_key(show_id, user_id)) == 1


async def join(redis: Redis, show_id: int, user_id: str) -> QueueStatus:
    """Join the queue. Joining again changes nothing and returns the position."""
    admitted, position = await redis.eval(
        JOIN_LUA,
        4,
        queue_key(show_id),
        f"{queue_key(show_id)}:seq",
        admitted_key(show_id, user_id),
        ACTIVE_SHOWS_KEY,
        user_id,
        show_id,
    )
    if admitted:
        status = await _admitted_status(redis, show_id, user_id)
        # None: the admission ran out between the two commands.
        return status or QueueStatus("admitted", None)
    return QueueStatus("waiting", int(position))


async def get_status(redis: Redis, show_id: int, user_id: str) -> QueueStatus | None:
    """None if the user is neither waiting nor admitted (never joined, or expired)."""
    for _ in range(2):  # the second pass covers "admitted between my two reads"
        if admitted := await _admitted_status(redis, show_id, user_id):
            return admitted
        rank = await redis.zrank(queue_key(show_id), user_id)
        if rank is not None:
            return QueueStatus("waiting", rank + 1)
    return None


async def queue_sizes(redis: Redis, show_ids: list[int]) -> dict[int, int]:
    """How many people wait in each show's queue, in ONE round trip."""
    if not show_ids:
        return {}
    async with redis.pipeline(transaction=False) as pipe:
        for show_id in show_ids:
            pipe.zcard(queue_key(show_id))
        sizes = await pipe.execute()
    return dict(zip(show_ids, (int(n) for n in sizes), strict=True))


async def admit_next(redis: Redis, show_id: int, n: int, ttl_ms: int) -> list[str]:
    """Pop the `n` earliest users and mark them admitted for `ttl_ms`."""
    users = await redis.eval(
        ADMIT_LUA, 2, queue_key(show_id), ACTIVE_SHOWS_KEY, n, ttl_ms, show_id
    )
    return [u.decode() for u in users]
