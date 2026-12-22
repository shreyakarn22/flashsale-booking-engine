"""Dev only: registered when MOCK_GATEWAY_ENABLED is true."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import error_response
from app.repositories import payments as repo
from app.schemas.errors import ErrorResponse
from app.schemas.payments import MockCompletion, MockCompletionResult
from app.services import mock_gateway as service
from app.services.webhooks import webhook_secret

logger = logging.getLogger("app.mock_gateway")
router = APIRouter(tags=["mock gateway (dev only)"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post(
    "/mock-gateway/attempts/{attempt_id}/complete",
    summary="Finish a pending payment attempt and send the webhook",
    response_model=MockCompletionResult,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown payment attempt"},
        409: {"model": ErrorResponse, "description": "The attempt is not pending"},
        502: {"model": ErrorResponse, "description": "The webhook was not accepted"},
        503: {"model": ErrorResponse, "description": "No webhook secret configured"},
    },
)
async def complete_attempt(
    attempt_id: uuid.UUID,
    payload: MockCompletion,
    db: SessionDep,
    request: Request,
):
    settings = request.app.state.settings
    secret = webhook_secret(settings)
    if secret is None:
        return error_response(
            request, 503, "payments_not_configured", "Payments are not configured"
        )
    attempt = await repo.find_attempt(db, attempt_id)
    # Give the connection back: the webhook request needs one of its own.
    await db.rollback()
    if attempt is None:
        return error_response(
            request, 404, "attempt_not_found", "Payment attempt not found"
        )
    if attempt.status != "pending":
        return error_response(
            request, 409, "attempt_not_pending", "This attempt is already finished"
        )
    if payload.outcome == "pending_forever":
        return MockCompletionResult(outcome=payload.outcome, webhook_sent=False)

    body, headers = service.build_webhook(
        secret, attempt_id, succeeded=payload.outcome == "success"
    )
    try:
        await request.app.state.webhook_sender(
            settings.mock_gateway_webhook_url, body, headers
        )
    except Exception:
        logger.error(
            "webhook delivery failed",
            exc_info=True,
            extra={
                "attempt_id": str(attempt_id),
                "url": settings.mock_gateway_webhook_url,
            },
        )
        return error_response(
            request, 502, "webhook_delivery_failed", "The webhook was not delivered"
        )
    return MockCompletionResult(outcome=payload.outcome, webhook_sent=True)
