import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.rate_limit import enforce
from app.db import get_redis, get_session
from app.errors import HoldExpired, PaymentExists, SeatAlreadyBooked, error_response
from app.repositories import payments as repo
from app.schemas.errors import ErrorResponse
from app.schemas.payments import AttemptOut, PaymentCreate, PaymentCreated, PaymentOut
from app.services import payments as service
from app.services.idempotent_booking import IdempotencyKeyReused

router = APIRouter(tags=["payments"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


@router.post(
    "/payments",
    summary="Pay for a hold, or retry after a failure (idempotent)",
    status_code=201,
    response_model=PaymentCreated,
    responses={
        409: {
            "model": ErrorResponse,
            "description": "A seat is already booked, or the hold already has a "
            "payment under another key",
        },
        410: {"model": ErrorResponse, "description": "The hold has expired"},
        422: {
            "model": ErrorResponse,
            "description": "Bad body, missing Idempotency-Key, or the key was "
            "already used for another hold",
        },
        429: {"model": ErrorResponse, "description": "Rate limited (Retry-After)"},
        503: {"model": ErrorResponse, "description": "Redis is unavailable"},
    },
)
async def create_payment(
    payload: PaymentCreate,
    db: SessionDep,
    redis: RedisDep,
    request: Request,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=255)],
):
    # The body has no user_id: the bucket belongs to whoever owns the hold.
    user_id = await service.hold_owner(db, redis, payload.hold_token)
    if user_id is not None:
        await enforce(request, "payments", user_id)

    try:
        started = await service.start_payment(
            db,
            redis,
            request.app.state.settings,
            token=payload.hold_token,
            key=idempotency_key,
        )
        await db.commit()
    except HoldExpired:
        await db.rollback()
        return error_response(
            request, 410, "hold_expired", "The hold has expired or does not exist"
        )
    except SeatAlreadyBooked as exc:
        await db.rollback()
        return error_response(
            request,
            409,
            "seat_already_booked",
            "One or more seats are already booked",
            {"seat_ids": list(exc.seat_ids)},
        )
    except PaymentExists as exc:
        await db.rollback()
        return error_response(
            request,
            409,
            "payment_exists",
            "This hold already has a payment",
            {"payment_id": str(exc.payment_id)},
        )
    except IdempotencyKeyReused:
        await db.rollback()
        return error_response(
            request,
            422,
            "idempotency_key_reused",
            "This Idempotency-Key was already used with a different request",
        )
    except Exception:
        await db.rollback()
        raise
    return PaymentCreated(
        payment_id=started.payment_id,
        gateway_session_id=started.attempt_id,
        amount_paise=started.amount_paise,
        hold_expires_at=started.hold_expires_at,
    )


@router.get(
    "/payments/{payment_id}",
    summary="Payment status, attempts and booking",
    response_model=PaymentOut,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown payment"},
        422: {"model": ErrorResponse, "description": "payment_id is not a UUID"},
    },
)
async def get_payment(payment_id: uuid.UUID, db: SessionDep, request: Request):
    payment = await repo.find_payment(db, payment_id)
    if payment is None:
        return error_response(request, 404, "payment_not_found", "Payment not found")
    hold = await repo.get_hold(db, payment.hold_id)
    assert hold is not None
    return PaymentOut(
        payment_id=payment.id,
        status=payment.status,
        amount_paise=payment.amount_paise,
        show_id=hold.show_id,
        seat_ids=hold.seat_ids,
        hold_expires_at=hold.expires_at,
        attempts=[
            AttemptOut(
                id=a.id,
                status=a.status,
                created_at=a.created_at,
                finished_at=a.finished_at,
            )
            for a in await repo.list_attempts(db, payment.id)
        ],
        booking_id=await repo.first_booking_id(db, payment.id),
    )
