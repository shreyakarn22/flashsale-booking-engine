import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.rate_limit import rate_limit
from app.db import get_redis, get_session
from app.errors import (
    HoldExpired,
    HoldMismatch,
    SeatAlreadyBooked,
    SeatHeld,
    SeatNotFound,
    error_response,
)
from app.repositories import bookings as bookings_repo
from app.repositories import holds as holds_repo
from app.schemas.bookings import (
    BookingCreate,
    BookingOut,
    BookingsCreated,
    MatchOut,
    OrderSeatOut,
)
from app.schemas.errors import ErrorResponse
from app.services.idempotent_booking import IdempotencyKeyReused, book_idempotently

logger = logging.getLogger("app.bookings")
router = APIRouter(tags=["bookings"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def _domain_error(request: Request, exc: Exception) -> Response:
    """Turn a booking error into the project's error shape."""
    if isinstance(exc, SeatAlreadyBooked):
        return error_response(
            request,
            409,
            "seat_already_booked",
            "One or more seats are already booked",
            {"seat_ids": list(exc.seat_ids)},
        )
    if isinstance(exc, SeatNotFound):
        return error_response(
            request,
            404,
            "seat_not_found",
            "One or more seats do not exist in this show",
            {"seat_ids": list(exc.seat_ids)},
        )
    if isinstance(exc, SeatHeld):
        return error_response(
            request,
            409,
            "seat_held",
            "One or more seats are held",
            {"seat_ids": list(exc.seat_ids)},
        )
    if isinstance(exc, HoldExpired):
        return error_response(
            request, 410, "hold_expired", "The hold has expired or does not exist"
        )
    if isinstance(exc, HoldMismatch):
        return error_response(
            request,
            403,
            "hold_mismatch",
            "The hold belongs to another user or covers other seats",
        )
    return error_response(
        request,
        422,
        "idempotency_key_reused",
        "This Idempotency-Key was already used with a different request",
    )


@router.post(
    "/bookings",
    summary="Book seats (idempotent)",
    status_code=201,
    response_model=BookingsCreated,
    dependencies=[Depends(rate_limit("bookings"))],
    responses={
        403: {"model": ErrorResponse, "description": "The hold is not this user's"},
        404: {"model": ErrorResponse, "description": "A seat is not in this show"},
        409: {
            "model": ErrorResponse,
            "description": "A seat is already booked, or held (direct path)",
        },
        410: {"model": ErrorResponse, "description": "The hold has expired"},
        429: {"model": ErrorResponse, "description": "Rate limited (Retry-After)"},
        503: {"model": ErrorResponse, "description": "Redis is unavailable"},
        422: {
            "model": ErrorResponse,
            "description": "Bad body, missing Idempotency-Key, or the key was "
            "already used with a different body",
        },
    },
)
async def create_booking(
    payload: BookingCreate,
    db: SessionDep,
    redis: RedisDep,
    request: Request,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=255)],
):
    strategy = request.app.state.settings.booking_lock_strategy
    # The route owns the transaction: commit on success, roll back on any error.
    try:
        body = await book_idempotently(
            db,
            redis,
            key=idempotency_key,
            show_id=payload.show_id,
            seat_ids=payload.seat_ids,
            user_id=payload.user_id,
            strategy=strategy,
            hold_token=payload.hold_token,
        )
        await db.commit()
    except (
        SeatAlreadyBooked,
        SeatNotFound,
        SeatHeld,
        HoldExpired,
        HoldMismatch,
        IdempotencyKeyReused,
    ) as exc:
        await db.rollback()
        return _domain_error(request, exc)
    except Exception:
        await db.rollback()
        raise
    # Consume the hold only now that the booking is committed. If Redis fails
    # here the booking stands and the hold simply runs out by its TTL.
    if payload.hold_token is not None:
        try:
            await holds_repo.release(redis, payload.hold_token)
        except Exception:
            logger.warning("could not consume hold after booking", exc_info=True)
    # The stored text is sent as-is: a replay is byte-identical to the original.
    return Response(content=body, status_code=201, media_type="application/json")


@router.get(
    "/bookings/{booking_id}",
    summary="Fetch one booking",
    response_model=BookingOut,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown booking"},
        422: {"model": ErrorResponse, "description": "booking_id is not a UUID"},
    },
)
async def get_booking(booking_id: uuid.UUID, db: SessionDep, request: Request):
    booking = await bookings_repo.get_booking(db, booking_id)
    if booking is None:
        return error_response(request, 404, "booking_not_found", "Booking not found")
    seats = await bookings_repo.order_seats(db, booking)
    match = await bookings_repo.match_info(db, booking.show_id)
    total = None
    if booking.payment_id is not None:
        total = await bookings_repo.amount_paid(db, booking.payment_id)
    return BookingOut(
        **vars(booking),
        match=MatchOut(**vars(match)),
        seats=[OrderSeatOut(**vars(s)) for s in seats],
        total_paise=total,
        qr_payload=str(seats[0].booking_id),
    )
