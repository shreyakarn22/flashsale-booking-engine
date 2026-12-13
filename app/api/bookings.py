import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import SeatAlreadyBooked, SeatNotFound, error_response
from app.repositories import bookings as bookings_repo
from app.schemas.bookings import BookingCreate, BookingOut, BookingsCreated
from app.schemas.errors import ErrorResponse
from app.services.idempotent_booking import IdempotencyKeyReused, book_idempotently

router = APIRouter(tags=["bookings"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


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
    responses={
        404: {"model": ErrorResponse, "description": "A seat is not in this show"},
        409: {"model": ErrorResponse, "description": "A seat is already booked"},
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
    request: Request,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=255)],
):
    strategy = request.app.state.settings.booking_lock_strategy
    # The route owns the transaction: commit on success, roll back on any error.
    try:
        body = await book_idempotently(
            db,
            key=idempotency_key,
            show_id=payload.show_id,
            seat_ids=payload.seat_ids,
            user_id=payload.user_id,
            strategy=strategy,
        )
        await db.commit()
    except (SeatAlreadyBooked, SeatNotFound, IdempotencyKeyReused) as exc:
        await db.rollback()
        return _domain_error(request, exc)
    except Exception:
        await db.rollback()
        raise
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
    return BookingOut(**vars(booking))
