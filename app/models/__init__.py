"""Importing this package registers every table on Base.metadata.

Alembic's autogenerate needs that.
"""

from app.models.base import Base
from app.models.booking import Booking
from app.models.hold import Hold
from app.models.idempotency_key import IdempotencyKey
from app.models.outbox import OutboxEvent
from app.models.payment import Payment
from app.models.seat import Seat
from app.models.show import Show
from app.models.venue import Venue

__all__ = [
    "Base",
    "Booking",
    "Hold",
    "IdempotencyKey",
    "OutboxEvent",
    "Payment",
    "Seat",
    "Show",
    "Venue",
]
