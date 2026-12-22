import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from pydantic import ValidationError
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_redis, get_session
from app.errors import UnknownAttempt, error_response
from app.repositories import holds as holds_repo
from app.schemas.errors import ErrorResponse
from app.schemas.payments import WebhookAck, WebhookEvent
from app.services import seat_events
from app.services import webhooks as service

logger = logging.getLogger("app.webhooks")
router = APIRouter(tags=["webhooks"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


@router.post(
    "/webhooks/payments",
    summary="Payment result from the gateway (signed)",
    response_model=WebhookAck,
    responses={
        401: {"model": ErrorResponse, "description": "Bad signature or old timestamp"},
        404: {"model": ErrorResponse, "description": "Unknown payment attempt"},
        422: {"model": ErrorResponse, "description": "Bad body"},
        503: {"model": ErrorResponse, "description": "No webhook secret configured"},
    },
    # The body is read raw (the signature covers the exact bytes), so it is
    # described here by hand.
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": WebhookEvent.model_json_schema()}
            },
        }
    },
)
async def payment_webhook(
    request: Request,
    db: SessionDep,
    redis: RedisDep,
    x_webhook_timestamp: Annotated[str | None, Header()] = None,
    x_webhook_signature: Annotated[str | None, Header()] = None,
):
    settings = request.app.state.settings
    secret = service.webhook_secret(settings)
    if secret is None:
        return error_response(
            request, 503, "payments_not_configured", "Payments are not configured"
        )
    body = await request.body()
    # Nothing in the body is looked at until the signature has been checked.
    if not service.is_authentic(
        secret,
        timestamp=x_webhook_timestamp,
        signature=x_webhook_signature,
        body=body,
        tolerance_seconds=settings.webhook_tolerance_seconds,
    ):
        return error_response(
            request, 401, "invalid_signature", "Webhook signature check failed"
        )
    try:
        event = WebhookEvent.model_validate_json(body)
    except ValidationError:
        return error_response(
            request, 422, "validation_error", "Request validation failed"
        )

    try:
        result = await service.process_event(
            db,
            redis,
            settings,
            event_id=event.event_id,
            succeeded=event.type == "payment.succeeded",
            attempt_id=event.attempt_id,
        )
        await db.commit()
    except UnknownAttempt:
        await db.rollback()
        return error_response(
            request, 404, "attempt_not_found", "Payment attempt not found"
        )
    except Exception:
        await db.rollback()
        raise
    # Only after the commit. If Redis fails here the hold runs out by its TTL.
    if result.release_token is not None:
        try:
            released = await holds_repo.release(redis, result.release_token)
            if released is not None and result.seats_lost is not None:
                await seat_events.announce_available(
                    redis,
                    released.show_id,
                    [s for s in released.seat_ids if s not in result.seats_lost],
                )
        except Exception:
            logger.warning("could not consume hold after payment", exc_info=True)
    return WebhookAck(outcome=result.outcome)
