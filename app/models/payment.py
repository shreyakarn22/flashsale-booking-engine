import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("idempotency_key"),
        CheckConstraint("amount_paise >= 0", name="amount_paise_non_negative"),
        CheckConstraint(
            "status IN ('created', 'pending', 'awaiting_retry', "
            "'succeeded', 'failed', 'needs_refund')",
            name="status_allowed",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    # Not unique in the database; the service allows one payment per hold by
    # locking the hold row first. The webhook finds the seats through it.
    hold_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("holds.id"), index=True)
    amount_paise: Mapped[int]  # BIGINT paise via Base.type_annotation_map
    status: Mapped[str] = mapped_column(Text, server_default="created")
    idempotency_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
