import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, field_validator

MAX_SEATS_PER_BOOKING = 6
MAX_BIGINT = 2**63 - 1  # a larger id would make Postgres fail with a 500

SeatId = Annotated[int, Field(ge=1, le=MAX_BIGINT)]


class SeatSelection(BaseModel):
    """A user choosing 1 to 6 distinct seats of one show (holds and bookings)."""

    show_id: Annotated[int, Field(ge=1, le=MAX_BIGINT)]
    seat_ids: Annotated[
        list[SeatId], Field(min_length=1, max_length=MAX_SEATS_PER_BOOKING)
    ]
    # Text, no auth yet. NUL is rejected because Postgres text cannot hold it.
    user_id: Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")]

    @field_validator("seat_ids")
    @classmethod
    def seat_ids_are_unique(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("seat_ids must be unique")
        return value


class BookingCreate(SeatSelection):
    # Optional: without it the booking takes the direct path (seats must not be held).
    hold_token: Annotated[str, Field(min_length=1, max_length=128)] | None = None


class BookedSeat(BaseModel):
    id: uuid.UUID
    seat_id: int


class BookingsCreated(BaseModel):
    show_id: int
    user_id: str
    bookings: list[BookedSeat]


class MatchOut(BaseModel):
    show_id: int
    name: str
    home_team: str | None
    away_team: str | None
    starts_at: datetime
    venue_name: str
    city: str | None


class OrderSeatOut(BaseModel):
    booking_id: uuid.UUID
    seat_id: int
    seat_no: str
    tier: str
    block_code: str | None  # null for old flat seats, as are the next four
    stand_name: str | None
    level: str | None
    row_label: str | None
    seat_number: int | None


class BookingOut(BaseModel):
    # This one booking (one seat).
    id: uuid.UUID
    show_id: int
    seat_id: int
    user_id: str
    status: str
    payment_id: uuid.UUID | None
    # The whole order it belongs to.
    match: MatchOut
    seats: list[OrderSeatOut]
    total_paise: int | None  # what was paid; null for a booking with no payment
    qr_payload: str  # the order's booking id, the same for every seat of it
