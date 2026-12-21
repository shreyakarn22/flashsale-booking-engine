from datetime import datetime

from sqlalchemy import ForeignKey, Identity, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Show(Base):
    __tablename__ = "shows"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id"))
    name: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime]  # timestamptz via Base.type_annotation_map
    # Short team codes ("MI", "CSK"); null for shows made before this feature.
    home_team: Mapped[str | None] = mapped_column(Text)
    away_team: Mapped[str | None] = mapped_column(Text)
    # Null = on sale already. A time in the future = "opens at".
    sale_opens_at: Mapped[datetime | None]
    # True: this show uses the waiting room even when WAITING_ROOM_REQUIRED is off.
    waiting_room_enabled: Mapped[bool] = mapped_column(server_default=text("false"))
