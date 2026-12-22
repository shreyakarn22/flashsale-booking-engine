"""Rate limit a write endpoint by user_id (usually the one in the body).

Known gap (decision 006): user_id comes from the request body and there is no
authentication yet, so a caller can pick any user_id. The follow-up is a
per-IP bucket next to this one.
"""

import logging
import math
from collections.abc import Awaitable, Callable

from fastapi import Request

from app.errors import RateLimited
from app.services import rate_limit as limiter

logger = logging.getLogger("app.rate_limit")


def rate_limit(scope: str) -> Callable[[Request], Awaitable[None]]:
    """A dependency with its own bucket per `scope` ("holds", "bookings", ...)."""

    async def dependency(request: Request) -> None:
        user_id = await _user_id(request)
        if user_id is None:
            return  # no usable user_id: validation will answer with a 422
        await enforce(request, scope, user_id)

    return dependency


async def enforce(request: Request, scope: str, user_id: str) -> None:
    """Spend one token of this user's `scope` bucket or raise RateLimited.

    For endpoints that learn the user from something other than the body.
    """
    settings = request.app.state.settings
    redis = getattr(request.app.state, "redis", None)
    if not settings.rate_limit_enabled or redis is None:
        return
    try:
        decision = await limiter.check(
            redis,
            scope,
            user_id,
            capacity=settings.rate_limit_capacity,
            refill_per_second=settings.rate_limit_refill_per_second,
        )
    except Exception:
        # Fail open: a broken limiter must not stop ticket sales.
        logger.warning(
            "rate limiter unavailable, letting request through", exc_info=True
        )
        return
    if not decision.allowed:
        raise RateLimited(max(1, math.ceil(decision.retry_after_ms / 1000)))


async def _user_id(request: Request) -> str | None:
    try:
        body = await request.json()  # cached: the route can still read the body
    except Exception:
        return None
    user_id = body.get("user_id") if isinstance(body, dict) else None
    if isinstance(user_id, str) and 0 < len(user_id) <= 128:
        return user_id
    return None
