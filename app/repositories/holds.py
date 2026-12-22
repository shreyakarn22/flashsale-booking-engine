"""Seat holds in Redis: key layout and the Lua scripts that guard it.

Redis is the source of truth for holds (decision 003, 006). Keys:

  hold:{show}:seat:{seat}  = token       one per held seat, expires with the hold
  hold:tok:{token}         = hash        show, user, seats (sorted, comma-separated)
  hold:user:{show}:{user}  = zset        member seat id, score = expiry in ms
  hold:idem:{user}:{key}   = string      "request_hash|token|expires_ms"

Every key of one hold gets the SAME expiry instant, computed once inside the
script from Redis TIME. A script runs alone: no other command can run between
its first and last line, which is what makes "all seats or none" safe.

The scripts build some key names themselves (the seat keys of a token). That is
fine on one Redis node, but it would need hash tags on a cluster.
"""

from dataclasses import dataclass
from typing import Literal

from redis.asyncio import Redis


def seat_key(show_id: int, seat_id: int) -> str:
    return f"hold:{show_id}:seat:{seat_id}"


def token_key(token: str) -> str:
    return f"hold:tok:{token}"


def user_key(show_id: int, user_id: str) -> str:
    return f"hold:user:{show_id}:{user_id}"


def idem_key(user_id: str, key: str) -> str:
    return f"hold:idem:{user_id}:{key}"


# KEYS: 1 token key, 2 user zset, 3 idempotency key, 4.. seat keys
# ARGV: 1 token, 2 ttl ms, 3 per-user limit, 4 show, 5 user, 6 request hash,
#       7 token key prefix, 8.. seat ids (same order as the seat keys)
# Returns: {1, expires} created | {2, token, expires} replay | {3} key reused
#          | {0, seat ids...} some seat is held | {4, held} over the limit
HOLD_LUA = """
local n = #KEYS - 3
local t = redis.call('TIME')
local now = t[1] * 1000 + math.floor(t[2] / 1000)
local expires = string.format('%.0f', now + tonumber(ARGV[2]))

local prev = redis.call('GET', KEYS[3])
if prev then
  local h, tk, ex = string.match(prev, '^([^|]*)|([^|]*)|(.*)$')
  if h ~= ARGV[6] then return {3} end
  if redis.call('EXISTS', ARGV[7] .. tk) == 1 then return {2, tk, ex} end
end

local taken = {0}
for i = 1, n do
  if redis.call('EXISTS', KEYS[3 + i]) == 1 then taken[#taken + 1] = ARGV[7 + i] end
end
if #taken > 1 then return taken end

redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', now)
local held = redis.call('ZCARD', KEYS[2])
if held + n > tonumber(ARGV[3]) then return {4, held} end

local seats = {}
for i = 1, n do
  redis.call('SET', KEYS[3 + i], ARGV[1], 'PXAT', expires)
  redis.call('ZADD', KEYS[2], expires, ARGV[7 + i])
  seats[#seats + 1] = ARGV[7 + i]
end
redis.call('HSET', KEYS[1], 'show', ARGV[4], 'user', ARGV[5],
           'seats', table.concat(seats, ','))
redis.call('PEXPIREAT', KEYS[1], expires)
local latest = redis.call('ZRANGE', KEYS[2], -1, -1, 'WITHSCORES')[2]
redis.call('PEXPIREAT', KEYS[2], string.format('%.0f', tonumber(latest)))
redis.call('SET', KEYS[3], ARGV[6] .. '|' .. ARGV[1] .. '|' .. expires, 'PXAT', expires)
return {1, expires}
"""

# KEYS: 1 token key.  ARGV: 1 token.
# Returns {show, freed seat ids...}, or {} if there was no such hold.
# A seat key is deleted only while it still holds THIS token (compare-and-delete).
RELEASE_LUA = """
local h = redis.call('HMGET', KEYS[1], 'show', 'user', 'seats')
if not h[1] then return {} end
local freed = {h[1]}
local zkey = 'hold:user:' .. h[1] .. ':' .. h[2]
for seat in string.gmatch(h[3], '[^,]+') do
  local k = 'hold:' .. h[1] .. ':seat:' .. seat
  if redis.call('GET', k) == ARGV[1] then
    redis.call('DEL', k)
    redis.call('ZREM', zkey, seat)
    freed[#freed + 1] = seat
  end
end
redis.call('DEL', KEYS[1])
return freed
"""

# KEYS: 1 token key.  ARGV: 1 token, 2 show, 3 user, 4 sorted seats (csv).
# Returns 1 ok | 2 unknown/expired/seat no longer ours | 3 other user/show/seats.
CHECK_LUA = """
local h = redis.call('HMGET', KEYS[1], 'show', 'user', 'seats')
if not h[1] then return 2 end
if h[1] ~= ARGV[2] or h[2] ~= ARGV[3] or h[3] ~= ARGV[4] then return 3 end
for seat in string.gmatch(h[3], '[^,]+') do
  if redis.call('GET', 'hold:' .. h[1] .. ':seat:' .. seat) ~= ARGV[1] then
    return 2
  end
end
return 1
"""


# KEYS: 1 token key.  ARGV: 1 token.
# Returns {show, user, seats csv, expires ms} while the hold still owns every
# one of its seats, else {}.
READ_LUA = """
local h = redis.call('HMGET', KEYS[1], 'show', 'user', 'seats')
if not h[1] then return {} end
for seat in string.gmatch(h[3], '[^,]+') do
  if redis.call('GET', 'hold:' .. h[1] .. ':seat:' .. seat) ~= ARGV[1] then
    return {}
  end
end
return {h[1], h[2], h[3], redis.call('PEXPIRETIME', KEYS[1])}
"""


@dataclass(frozen=True)
class LiveHold:
    show_id: int
    user_id: str
    seat_ids: list[int]
    expires_ms: int


@dataclass(frozen=True)
class HoldAttempt:
    status: Literal["created", "replayed", "key_reused", "conflict", "limit"]
    token: str | None = None
    expires_ms: int | None = None
    seat_ids: tuple[int, ...] = ()


async def create_hold(
    redis: Redis,
    *,
    token: str,
    show_id: int,
    seat_ids: list[int],
    user_id: str,
    idempotency_key: str,
    request_hash: str,
    ttl_ms: int,
    limit: int,
) -> HoldAttempt:
    """Hold every seat for `token`, or none. `seat_ids` must be sorted."""
    keys = [
        token_key(token),
        user_key(show_id, user_id),
        idem_key(user_id, idempotency_key),
        *(seat_key(show_id, s) for s in seat_ids),
    ]
    args = [
        token,
        ttl_ms,
        limit,
        show_id,
        user_id,
        request_hash,
        "hold:tok:",
        *seat_ids,
    ]
    result = await redis.eval(HOLD_LUA, len(keys), *keys, *args)
    code = int(result[0])
    if code == 1:
        return HoldAttempt("created", token, int(result[1]))
    if code == 2:
        return HoldAttempt("replayed", result[1].decode(), int(result[2]))
    if code == 3:
        return HoldAttempt("key_reused")
    if code == 4:
        return HoldAttempt("limit")
    return HoldAttempt("conflict", seat_ids=tuple(int(x) for x in result[1:]))


@dataclass(frozen=True)
class Released:
    show_id: int
    seat_ids: list[int]  # the seats this call actually freed


async def release(redis: Redis, token: str) -> Released | None:
    """Release (or consume) a hold. Safe to repeat. None if there was none."""
    result = await redis.eval(RELEASE_LUA, 1, token_key(token), token)
    if not result:
        return None
    return Released(int(result[0]), [int(s) for s in result[1:]])


async def verify(
    redis: Redis, *, token: str, show_id: int, user_id: str, seat_ids: list[int]
) -> Literal["ok", "expired", "mismatch"]:
    """Does `token` belong to this user and show, and own exactly these seats?"""
    seats = ",".join(str(s) for s in sorted(seat_ids))
    code = await redis.eval(
        CHECK_LUA, 1, token_key(token), token, show_id, user_id, seats
    )
    return {1: "ok", 2: "expired", 3: "mismatch"}[int(code)]


async def held_seat_ids(redis: Redis, show_id: int, seat_ids: list[int]) -> list[int]:
    """The seats (of those asked about) that are held now: ONE MGET."""
    if not seat_ids:
        return []
    values = await redis.mget([seat_key(show_id, s) for s in seat_ids])
    return [s for s, v in zip(seat_ids, values, strict=True) if v is not None]


async def read_hold(redis: Redis, token: str) -> LiveHold | None:
    """What a live hold covers. None if unknown, expired or released."""
    result = await redis.eval(READ_LUA, 1, token_key(token), token)
    if not result:
        return None
    show, user, seats, expires = result
    return LiveHold(
        show_id=int(show),
        user_id=user.decode(),
        seat_ids=[int(s) for s in seats.decode().split(",")],
        expires_ms=int(expires),
    )


async def seats_held_by_others(
    redis: Redis, show_id: int, seat_ids: list[int], token: str
) -> list[int]:
    """The seats (of those asked about) held now under a DIFFERENT token."""
    values = await redis.mget([seat_key(show_id, s) for s in seat_ids])
    return [
        s
        for s, v in zip(seat_ids, values, strict=True)
        if v is not None and v.decode() != token
    ]
