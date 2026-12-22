"""Live seat updates as Server-Sent Events.

    event: snapshot   data: the same body as GET /shows/{id}/seats
    event: seats      data: one change (see services/seat_events.py)
    : ping            a comment, sent when nothing has happened for a while

Each instance subscribes to Redis itself, so a change made through any instance
reaches every client. The stream ends if Redis drops; the browser's EventSource
reconnects and gets a new snapshot.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.api.shows import ShowId, build_seat_map
from app.errors import error_response
from app.repositories import shows as shows_repo
from app.schemas.errors import ErrorResponse
from app.services import seat_events

logger = logging.getLogger("app.stream")
router = APIRouter(tags=["shows"])

SUBSCRIBE_TIMEOUT_SECONDS = 5.0


def _event(name: str, data: str) -> str:
    return f"event: {name}\ndata: {data}\n\n"


async def seat_stream(
    redis: Redis,
    show_id: int,
    load_snapshot: Callable[[], Awaitable[str]],
    heartbeat_seconds: float,
) -> AsyncIterator[str]:
    pubsub = redis.pubsub()
    try:
        # Subscribe BEFORE reading the snapshot: a change made in between is
        # then waiting in the subscription. The other way round it is lost.
        await pubsub.subscribe(seat_events.channel(show_id))
        confirmed = await pubsub.get_message(timeout=SUBSCRIBE_TIMEOUT_SECONDS)
        if confirmed is None:
            return
        yield _event("snapshot", await load_snapshot())

        loop = asyncio.get_running_loop()
        ping_at = loop.time() + heartbeat_seconds
        while True:
            message = await pubsub.get_message(timeout=max(0, ping_at - loop.time()))
            if message is None:
                if loop.time() < ping_at:
                    continue
                yield ": ping\n\n"
            elif message["type"] == "message":
                yield _event("seats", message["data"].decode())
            else:
                # A second "subscribe": redis-py reconnected on its own, and
                # anything published meanwhile is gone.
                return
            ping_at = loop.time() + heartbeat_seconds
    except (RedisError, OSError):
        logger.warning("seat stream lost redis", exc_info=True)
    finally:
        await pubsub.aclose()


@router.get(
    "/shows/{show_id}/seats/stream",
    summary="Live seat map (Server-Sent Events)",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "`snapshot` (a SeatMapOut), then `seats` changes: "
            '{"type": "seats", "show_id": 1, "status": '
            '"held" | "available" | "booked", "seat_ids": [4, 5]}',
        },
        404: {"model": ErrorResponse, "description": "Unknown show"},
        422: {"model": ErrorResponse, "description": "show_id is not an integer"},
        503: {"model": ErrorResponse, "description": "Redis is unavailable"},
    },
)
async def stream_seats(request: Request, show_id: ShowId):
    state = request.app.state
    # Sessions are opened and closed by hand: a request-scoped one would keep a
    # database connection for as long as the client watches.
    async with state.session_factory() as db:
        if not await shows_repo.show_exists(db, show_id):
            return error_response(request, 404, "show_not_found", "Show not found")

    # Streams hold a connection each, so they have their own pool.
    redis: Redis = getattr(state, "pubsub_redis", state.redis)
    await redis.ping()  # a 503 now, while a status code can still be sent

    async def load_snapshot() -> str:
        async with state.session_factory() as db:
            seat_map = await build_seat_map(
                db, state.redis, show_id, state.settings.booking_fee_bps
            )
        return seat_map.model_dump_json()

    return StreamingResponse(
        seat_stream(
            redis, show_id, load_snapshot, state.settings.sse_heartbeat_seconds
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
