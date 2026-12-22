from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.rate_limit import rate_limit
from app.db import get_redis, get_session
from app.errors import error_response
from app.repositories import shows as shows_repo
from app.schemas.errors import ErrorResponse
from app.schemas.queue import QueueJoin, QueueOut, QueueStatsOut
from app.services import waiting_room

router = APIRouter(tags=["queue"])

ShowId = Annotated[int, Path(ge=1, le=2**63 - 1)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def _queue_out(result: waiting_room.QueueStatus) -> QueueOut:
    until = result.admitted_until_ms
    return QueueOut(
        status=result.status,
        position=result.position,
        admitted_until=None
        if until is None
        else datetime.fromtimestamp(until / 1000, UTC),
    )


@router.post(
    "/shows/{show_id}/queue",
    summary="Join the waiting room (safe to repeat)",
    response_model=QueueOut,
    dependencies=[Depends(rate_limit("queue"))],
    responses={
        404: {"model": ErrorResponse, "description": "Unknown show"},
        429: {"model": ErrorResponse, "description": "Rate limited (Retry-After)"},
        503: {"model": ErrorResponse, "description": "Redis is unavailable"},
    },
)
async def join_queue(
    show_id: ShowId,
    payload: QueueJoin,
    request: Request,
    redis: RedisDep,
    db: Annotated[AsyncSession, Depends(get_session)],
):
    if not await shows_repo.show_exists(db, show_id):
        return error_response(request, 404, "show_not_found", "Show not found")
    result = await waiting_room.join(redis, show_id, payload.user_id)
    return _queue_out(result)


# Declared BEFORE /queue/{user_id}: routes match in order, and otherwise
# "stats" would be read as a user id.
@router.get(
    "/shows/{show_id}/queue/stats",
    summary="How long is the waiting room?",
    response_model=QueueStatsOut,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown show"},
        503: {"model": ErrorResponse, "description": "Redis is unavailable"},
    },
)
async def queue_stats(
    show_id: ShowId,
    request: Request,
    redis: RedisDep,
    db: Annotated[AsyncSession, Depends(get_session)],
):
    if not await shows_repo.show_exists(db, show_id):
        return error_response(request, 404, "show_not_found", "Show not found")
    sizes = await waiting_room.queue_sizes(redis, [show_id])
    return QueueStatsOut(
        waiting_count=sizes[show_id],
        admit_per_second=request.app.state.settings.admit_per_second,
    )


@router.get(
    "/shows/{show_id}/queue/{user_id}",
    summary="Where am I in the waiting room?",
    response_model=QueueOut,
    responses={
        404: {"model": ErrorResponse, "description": "Not waiting and not admitted"},
        503: {"model": ErrorResponse, "description": "Redis is unavailable"},
    },
)
async def queue_status(
    show_id: ShowId,
    user_id: Annotated[str, Path(min_length=1, max_length=128)],
    request: Request,
    redis: RedisDep,
):
    result = await waiting_room.get_status(redis, show_id, user_id)
    if result is None:
        return error_response(
            request, 404, "not_in_queue", "This user is not in the queue"
        )
    return _queue_out(result)
