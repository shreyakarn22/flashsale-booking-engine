"""Token bucket in Redis, one bucket per (scope, user).

The bucket holds up to `capacity` tokens and gains `refill_per_second` tokens
every second; a request costs one. It lives in one Lua script because read,
refill and spend must happen as one step: two requests must never both spend
the last token. The clock is Redis TIME, so app servers need no synced clocks.
"""

from dataclasses import dataclass

from redis.asyncio import Redis

# KEYS: 1 bucket.  ARGV: 1 capacity, 2 refill rate in tokens per ms.
# Returns {allowed (1 or 0), retry_after_ms}.
BUCKET_LUA = """
local t = redis.call('TIME')
local now = t[1] * 1000 + math.floor(t[2] / 1000)
local cap = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local b = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(b[1])
local ts = tonumber(b[2])
if not tokens then tokens = cap; ts = now end
tokens = math.min(cap, tokens + math.max(0, now - ts) * rate)
local allowed = 0
local retry = 0
if tokens >= 1 then
  tokens = tokens - 1
  allowed = 1
else
  retry = math.ceil((1 - tokens) / rate)
end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'ts', now)
redis.call('PEXPIRE', KEYS[1], math.ceil((cap - tokens) / rate) + 1000)
return {allowed, retry}
"""


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    retry_after_ms: int


def bucket_key(scope: str, user_id: str) -> str:
    return f"rl:{scope}:{user_id}"


async def check(
    redis: Redis,
    scope: str,
    user_id: str,
    *,
    capacity: int,
    refill_per_second: float,
) -> RateDecision:
    """Spend one token, or say how long until there is one."""
    allowed, retry = await redis.eval(
        BUCKET_LUA, 1, bucket_key(scope, user_id), capacity, refill_per_second / 1000
    )
    return RateDecision(bool(allowed), int(retry))
