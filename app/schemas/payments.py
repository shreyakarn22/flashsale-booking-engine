import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field


class PaymentCreate(BaseModel):
    # No amount: the server computes it from the held seats.
    hold_token: Annotated[
        str, Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")
    ]


class PaymentCreated(BaseModel):
    payment_id: uuid.UUID
    # The attempt to complete at the gateway. A retry after a failure gets a new one.
    gateway_session_id: uuid.UUID
    amount_paise: int
    hold_expires_at: datetime  # UTC


PaymentStatus = Literal[
    "created", "pending", "awaiting_retry", "succeeded", "failed", "needs_refund"
]


class AttemptOut(BaseModel):
    id: uuid.UUID
    # needs_refund: the gateway charged this attempt after another had succeeded.
    status: Literal["pending", "succeeded", "failed", "needs_refund"]
    created_at: datetime
    finished_at: datetime | None


class PaymentOut(BaseModel):
    payment_id: uuid.UUID
    status: PaymentStatus
    amount_paise: int
    show_id: int
    seat_ids: list[int]
    hold_expires_at: datetime
    attempts: list[AttemptOut]
    # Set once the seats are booked; open it with GET /bookings/{booking_id}.
    booking_id: uuid.UUID | None


class WebhookEvent(BaseModel):
    event_id: Annotated[str, Field(min_length=1, max_length=255, pattern=r"^[^\x00]+$")]
    type: Literal["payment.succeeded", "payment.failed"]
    attempt_id: uuid.UUID  # the gateway_session_id from POST /payments


class WebhookAck(BaseModel):
    outcome: Literal["processed", "duplicate", "ignored"]


MockOutcome = Literal["success", "fail", "pending_forever"]


class MockCompletion(BaseModel):
    outcome: MockOutcome


class MockCompletionResult(BaseModel):
    outcome: MockOutcome
    webhook_sent: bool
