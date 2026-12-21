from sqlalchemy import Identity, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Venue(Base):
    __tablename__ = "venues"

    # Mapped[int] is BIGINT because of Base.type_annotation_map.
    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    # Nullable: venues made before the matches feature have neither.
    city: Mapped[str | None] = mapped_column(Text)
    # Which stadium drawing the frontend uses (frontend/src/venues/<key>.ts).
    layout_key: Mapped[str | None] = mapped_column(Text)
