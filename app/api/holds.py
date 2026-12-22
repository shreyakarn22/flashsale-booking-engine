from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Request, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.rate_limit import rate_limit
from app.db import get_redis, get_session
from app.errors import (
    HoldLimitExceeded,
    NotAdmitted,
    SeatAlreadyBooked,
    SeatHeld,
    SeatNotFound,
    error_response,
)
from app.repositories import holds as holds_repo
from app.schemas.errors import ErrorResponse
from app.schemas.holds import HoldCreate, HoldCreated
from app.services import holds as holds_service
from app.services import seat_events
from app.services.idempotent_booking import IdempotencyKeyReused

router = APIRouter(tags=["holds"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


@router.post(
    "/holds",
    summary="Hold seats for a few minutes, all or none (idempotent)",
    status_code=201,
    response_model=HoldCreated,
    dependencies=[Depends(rate_limit("holds"))],
    responses={
        403: {
            "model": ErrorResponse,
            "description": "Not admitted by the waiting room",
        },
        404: {"model": ErrorResponse, "description": "A seat is not in this show"},
        409: {
            "model": ErrorResponse,
            "description": "A seat is held or booked, or the per-user limit is hit",
        },
        422: {"model": ErrorResponse, "description": "Bad body or Idempotency-Key"},
        429: {"model": ErrorResponse, "description": "Rate limited (Retry-After)"},
        503: {"model": ErrorResponse, "description": "Redis is unavailable"},
    },
)
async def create_hold(
    payload: HoldCreate,
    db: SessionDep,
    redis: RedisDep,
    request: Request,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=255)],
):
    try:
        hold = await holds_service.create_hold(
            db,
            redis,
            request.app.state.settings,
            show_id=payload.show_id,
            seat_ids=payload.seat_ids,
            user_id=payload.user_id,
            idempotency_key=idempotency_key,
        )
    except NotAdmitted:
        return error_response(
            request, 403, "not_admitted", "Join the queue and wait to be admitted"
        )
    except SeatNotFound as exc:
        return error_response(
            request,
            404,
            "seat_not_found",
            "One or more seats do not exist in this show",
            {"seat_ids": list(exc.seat_ids)},
        )
    except SeatAlreadyBooked as exc:
        return error_response(
            request,
            409,
            "seat_already_booked",
            "One or more seats are already booked",
            {"seat_ids": list(exc.seat_ids)},
        )
    except SeatHeld as exc:
        return error_response(
            request,
            409,
            "seat_held",
            "One or more seats are held by somebody else",
            {"seat_ids": list(exc.seat_ids)},
        )
    except HoldLimitExceeded:
        return error_response(
            request,
            409,
            "hold_limit_exceeded",
            "You would hold more seats for this show than allowed",
        )
    except IdempotencyKeyReused:
        return error_response(
            request,
            422,
            "idempotency_key_reused",
            "This Idempotency-Key was already used with a different request",
        )
    return HoldCreated(
        token=hold.token, expires_at=hold.expires_at, seat_ids=hold.seat_ids
    )


@router.delete(
    "/holds/{token}",
    summary="Release a hold (always 204; safe to repeat)",
    status_code=204,
    responses={503: {"model": ErrorResponse, "description": "Redis is unavailable"}},
)
async def release_hold(
    redis: RedisDep, token: Annotated[str, Path(min_length=1, max_length=128)]
):
    # The token is the capability. Compare-and-delete in the script means a
    # token can only ever free seats that still carry that same token.
    released = await holds_repo.release(redis, token)
    if released is not None:
        await seat_events.announce_available(redis, released.show_id, released.seat_ids)
    return Response(status_code=204)
