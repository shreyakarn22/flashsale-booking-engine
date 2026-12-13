from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class SeatStatus(StrEnum):
    AVAILABLE = "available"
    HELD = "held"  # produced once holds live in Redis; never yet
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
