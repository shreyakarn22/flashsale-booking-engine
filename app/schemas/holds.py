from datetime import datetime

from pydantic import BaseModel

from app.schemas.bookings import SeatSelection


class HoldCreate(SeatSelection):
    pass


class HoldCreated(BaseModel):
    token: str
    expires_at: datetime  # UTC
    seat_ids: list[int]
