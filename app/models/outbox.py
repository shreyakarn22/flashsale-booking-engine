from datetime import datetime
from typing import Any

from sqlalchemy import Identity, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class OutboxEvent(Base):
    __tablename__ = "outbox"

    # An ever-increasing id gives the publisher a stable order.
    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    aggregate: Mapped[str] = mapped_column(Text)
    event_type: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # NULL until the event has been published.
    published_at: Mapped[datetime | None]
