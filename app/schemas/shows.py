from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class SeatStatus(StrEnum):
    AVAILABLE = "available"
    HELD = "held"  # read from Redis
    BOOKED = "booked"


class ShowOut(BaseModel):
    id: int
    name: str
    venue_name: str
    starts_at: datetime  # UTC
    seats_total: int
    seats_available: int


class SeatOut(BaseModel):
    id: int
    seat_no: str
    tier: str
    price_paise: int
    status: SeatStatus


class SeatMapOut(BaseModel):
    # False when Redis could not be read: held seats then show as available.
    holds_known: bool
    seats: list[SeatOut]
