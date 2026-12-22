import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PaymentAttempt(Base):
    """One try at paying. A retry adds a row under the SAME payment."""

    __tablename__ = "payment_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed', 'needs_refund')",
            name="status_allowed",
        ),
        # Partial unique indexes: Postgres itself refuses a second open attempt,
        # and a second successful one, for the same payment.
        Index(
            "uq_payment_attempts_one_pending",
            "payment_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index(
            "uq_payment_attempts_one_succeeded",
            "payment_id",
            unique=True,
            postgresql_where=text("status = 'succeeded'"),
        ),
    )

    # Also the mock gateway's session id: the webhook names the attempt by it.
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"), index=True)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    # clock_timestamp, not now(): attempts are ordered by this, and now() is
    # the start of the transaction, which may have waited for a lock.
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())
    # NULL while pending.
    finished_at: Mapped[datetime | None]
