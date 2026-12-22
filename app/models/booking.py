import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # The last guard against double booking, even if Redis loses its state.
        UniqueConstraint("show_id", "seat_id"),
        # The seat must belong to the booking's show. This also guarantees the
        # show exists, so there is no separate foreign key on show_id.
        ForeignKeyConstraint(["show_id", "seat_id"], ["seats.show_id", "seats.id"]),
        # Only 'confirmed' for now. Cancellation needs a different uniqueness
        # rule (see docs/progress.md open questions).
        CheckConstraint("status IN ('confirmed')", name="status_allowed"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    show_id: Mapped[int]
    seat_id: Mapped[int]
    user_id: Mapped[str] = mapped_column(Text)
    # Nullable: Monday and Tuesday bookings commit without a payment.
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payments.id"), index=True
    )
    status: Mapped[str] = mapped_column(Text, server_default="confirmed")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
