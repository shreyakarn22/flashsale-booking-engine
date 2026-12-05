from datetime import datetime

from sqlalchemy import ForeignKey, Identity, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Show(Base):
    __tablename__ = "shows"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id"))
    name: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime]  # timestamptz via Base.type_annotation_map
