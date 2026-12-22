from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from app.services.catalog import ShowStatus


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
    # Added for the matches screens. Null for shows made before them.
    city: str | None
    home_team: str | None  # short code, "MI"
    away_team: str | None
    sale_opens_at: datetime | None  # UTC; null = on sale already
    status: ShowStatus
    # Cheapest and dearest seat INCLUDING the booking fee; null with no seats.
    min_all_in_paise: int | None
    max_all_in_paise: int | None
    seats_left: int  # not booked; holds are in Redis, so a few may be held
    # People in the waiting room. Null when the show has no waiting room, or
    # when Redis could not be read (a guess would be a lie).
    waiting_count: int | None
    # Which stadium drawing the venue uses; null if it has none.
    layout_key: str | None


class BlockOut(BaseModel):
    block_code: str  # "N.L"
    stand_name: str  # "North Pavilion"
    level: Literal["lower", "upper"]
    price_paise: int  # before the fee
    fee_paise: int
    seats_left: int
    best_view_score: int | None  # best seat that is not restricted
    avg_view_score: int


class ShowDetailOut(ShowOut):
    booking_fee_bps: int  # 1000 = 10%
    blocks: list[BlockOut]  # empty for shows with no stadium layout


class SeatOut(BaseModel):
    id: int
    seat_no: str
    tier: str  # the PRICE band (platinum, gold ...), not the stadium level
    price_paise: int
    status: SeatStatus
    # Added for the stadium map. Null for old flat seats.
    block_code: str | None
    level: Literal["lower", "upper"] | None
    row_label: str | None
    seat_number: int | None
    view_score: int | None
    restricted_view: bool
    fee_paise: int  # booking fee for this seat


class SeatMapOut(BaseModel):
    # False when Redis could not be read: held seats then show as available.
    holds_known: bool
    seats: list[SeatOut]
