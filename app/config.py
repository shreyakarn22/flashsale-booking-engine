from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings. Real environment variables win over the .env file."""

    # extra="ignore": .env also holds the compose POSTGRES_* variables, which
    # the app does not use. Without this, pydantic would reject them.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str  # e.g. postgresql+asyncpg://user:pw@127.0.0.1:5432/db
    redis_url: str  # e.g. redis://127.0.0.1:6379/0
    log_level: str = "INFO"
    # How booking commits avoid double booking; see app/services/booking.py.
    booking_lock_strategy: Literal["pessimistic", "optimistic"] = "pessimistic"

    # Seat holds (Redis). A float so tests can use a 1 second hold.
    hold_ttl_seconds: float = Field(default=300.0, gt=0)
    max_held_seats_per_user: int = Field(default=6, ge=1)

    # Waiting room. Off by default, so older tests and k6 stay valid.
    waiting_room_required: bool = False
    admit_per_second: int = Field(default=10, ge=1)
    admit_ttl_seconds: float = Field(default=300.0, gt=0)

    # Booking fee in basis points (1000 = 10%), added per seat on top of the
    # price. POST /payments charges it.
    booking_fee_bps: int = Field(default=1000, ge=0, le=10_000)

    # Payment webhook. No default secret: a default would be public, so anyone
    # could forge a "payment succeeded". Unset means the webhook answers 503.
    webhook_secret: SecretStr | None = None
    webhook_tolerance_seconds: int = Field(default=300, gt=0)
    # Dev only: a fake gateway that can "complete" a payment. Off by default.
    mock_gateway_enabled: bool = False
    mock_gateway_webhook_url: str = "http://127.0.0.1:8000/webhooks/payments"

    # Outbox publisher (Celery). The delay doubles after every failed try.
    outbox_batch_size: int = Field(default=100, ge=1)
    outbox_max_attempts: int = Field(default=5, ge=1)
    outbox_backoff_seconds: float = Field(default=1.0, gt=0)

    # The sweeper fails an attempt still pending after this long.
    payment_pending_timeout_seconds: float = Field(default=120.0, gt=0)

    # POST /bookings idempotency keys are deleted after this long (24 h).
    idempotency_ttl_seconds: float = Field(default=86_400.0, gt=0)

    # Live seat updates (SSE). Each open stream holds one Redis connection.
    sse_heartbeat_seconds: float = Field(default=15.0, gt=0)
    sse_max_connections: int = Field(default=1000, ge=1)

    # Rate limiter: one token bucket per (endpoint, user_id).
    rate_limit_enabled: bool = True
    rate_limit_capacity: int = Field(default=30, ge=1)
    rate_limit_refill_per_second: float = Field(default=5.0, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
