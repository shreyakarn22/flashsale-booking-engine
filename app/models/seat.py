from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Integer,
    SmallInteger,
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
        # One seat per position. Old flat seats have NULLs here and never collide.
        UniqueConstraint("show_id", "block_code", "row_label", "seat_number"),
        CheckConstraint("level IN ('lower', 'upper')", name="level_allowed"),
        CheckConstraint("view_score BETWEEN 0 AND 100", name="view_score_range"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    show_id: Mapped[int] = mapped_column(ForeignKey("shows.id"))
    seat_no: Mapped[str] = mapped_column(Text)
    tier: Mapped[str] = mapped_column(Text)
    price_paise: Mapped[int]  # BIGINT paise via Base.type_annotation_map
    # Optimistic locking counter. Explicit Integer: a bare Mapped[int] would be
    # BIGINT here (see Base.type_annotation_map).
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))

    # Stadium position. All nullable: seats made before this feature are "flat".
    # `tier` above is the PRICE band; `level` is lower or upper in the stadium.
    block_code: Mapped[str | None] = mapped_column(Text)  # "N.L"
    stand_name: Mapped[str | None] = mapped_column(Text)  # "North Pavilion"
    level: Mapped[str | None] = mapped_column(Text)  # lower | upper
    row_label: Mapped[str | None] = mapped_column(Text)  # "A" nearest the ground
    seat_number: Mapped[int | None] = mapped_column(Integer)
    view_score: Mapped[int | None] = mapped_column(SmallInteger)  # 0..100
    restricted_view: Mapped[bool] = mapped_column(server_default=text("false"))
