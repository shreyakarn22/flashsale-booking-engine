from datetime import datetime
from typing import Any

from sqlalchemy import Identity, Index, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class OutboxEvent(Base):
    __tablename__ = "outbox"
    __table_args__ = (
        # The publisher reads only the rows still waiting, oldest first.
        Index(
            "ix_outbox_waiting",
            "id",
            postgresql_where=text("published_at IS NULL AND dead_lettered_at IS NULL"),
        ),
    )

    # An ever-increasing id gives the publisher a stable order.
    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    aggregate: Mapped[str] = mapped_column(Text)
    event_type: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # NULL until the event has been published.
    published_at: Mapped[datetime | None]
    # Failed tries so far, and when the next one is allowed (NULL = now).
    attempts: Mapped[int] = mapped_column(server_default="0")
    next_attempt_at: Mapped[datetime | None]
    last_error: Mapped[str | None] = mapped_column(Text)
    # Set when the publisher gives up. Clear it to have the row sent again.
    dead_lettered_at: Mapped[datetime | None]
