from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Seat(Base):
    __tablename__ = "seats"
    __table_args__ = (
        # One seat number per show.
        UniqueConstraint("show_id", "seat_no"),
        # Not in the spec's list: a foreign key can only point at a unique
        # target, and bookings needs (show_id, id) as that target so that a
        # booking's seat must belong to the booking's show.
        UniqueConstraint("show_id", "id"),
        CheckConstraint("price_paise >= 0", name="price_paise_non_negative"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    show_id: Mapped[int] = mapped_column(ForeignKey("shows.id"))
    seat_no: Mapped[str] = mapped_column(Text)
    tier: Mapped[str] = mapped_column(Text)
    price_paise: Mapped[int]  # BIGINT paise via Base.type_annotation_map
    # Optimistic locking counter. Explicit Integer: a bare Mapped[int] would be
    # BIGINT here (see Base.type_annotation_map).
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
