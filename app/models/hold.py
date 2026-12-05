import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Hold(Base):
    __tablename__ = "holds"
    __table_args__ = (
        UniqueConstraint("token"),
        CheckConstraint(
            "status IN ('active', 'consumed', 'released', 'expired')",
            name="status_allowed",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    show_id: Mapped[int] = mapped_column(ForeignKey("shows.id"))
    # Trade-off (docs/decisions/003): Postgres cannot put a foreign key on
    # array elements. Redis is the source of truth for holds; the bookings
    # constraints are the real guard.
    seat_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))
    # No users table yet, so no foreign key.
    user_id: Mapped[str] = mapped_column(Text)
    token: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(Text, server_default="active")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
