from datetime import datetime

from sqlalchemy import CheckConstraint, PrimaryKeyConstraint, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class IdempotencyKey(Base):
    """One row per successful POST /bookings, keyed by (user_id, Idempotency-Key).

    The row is inserted first in the request's transaction, so the primary key
    is the guard: only one request can own a key. A failed request rolls the
    row back, so failures are never stored.
    """

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "key"),
        CheckConstraint("char_length(key) BETWEEN 1 AND 255", name="key_length"),
    )

    user_id: Mapped[str] = mapped_column(Text)
    key: Mapped[str] = mapped_column(Text)
    # sha256 of the canonical request body: same key + other body is a client bug.
    request_hash: Mapped[str] = mapped_column(Text)
    # The exact JSON text of the 201 response, replayed verbatim. Text, not
    # JSONB: jsonb reorders keys, which would break byte-identical replays.
    # NULL only inside the owning transaction, between the insert and the update.
    response_body: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
