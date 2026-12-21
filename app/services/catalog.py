"""Pure rules for the match catalogue: booking fee, view score, show status.

No database, no Redis, no clock: everything a rule needs is an argument, so
each rule is easy to test on its own.
"""

from datetime import datetime
from enum import StrEnum
from typing import NamedTuple


def booking_fee(price_paise: int, fee_bps: int) -> int:
    """The booking fee for ONE seat, in integer paise, rounded half up.

    `fee_bps` is basis points: 1000 = 10%. Adding 5000 (half of 10000) before
    the floor division is what rounds .5 up. Integers only, so no float error.
    The fee is computed per seat, so n seats cost exactly n x (price + fee).
    """
    return (price_paise * fee_bps + 5_000) // 10_000


# --- view score (frontend spec section 8) ------------------------------------

# Row adjustment by row index (0 = row A, nearest the ground). Lower rows near
# the ground are worse; the best lower rows are further back. Upper tiers see
# the whole field and prefer the front.
ROW_ADJUSTMENT_LOWER = (-6, -3, 0, 2, 2)
ROW_ADJUSTMENT_UPPER = (3, 2, 1, 0, -1)
RESTRICTED_PENALTY = 35


class ViewScore(NamedTuple):
    score: int  # 0..100
    restricted: bool  # the sight screen partly blocks the pitch


def view_score(
    *,
    stand_view_tenths: int,
    upper: bool,
    straight: bool,
    row: int,
    seat: int,
    row_len: int,
) -> ViewScore:
    """The view of one seat, as the prototype computes it.

    score = stand view x 20 + row adjustment - 0.6 x (seats from the row centre)
    Seats in row A of a lower block of a straight stand, within 2.5 seats of the
    row centre, are restricted (behind the sight screen): minus 35 more.
    Rounded half up like JavaScript's Math.round (Python's round() rounds .5 to
    even), then clamped to 0..100.

    `stand_view_tenths` is the stand view x 10 (4.8 -> 48) and `row`/`seat` are
    0-based. Everything is done in tenths of a point so no float is involved:
    0.6 x |seat - centre| = 0.3 x |2 x seat - (row_len - 1)|.
    """
    adjustments = ROW_ADJUSTMENT_UPPER if upper else ROW_ADJUSTMENT_LOWER
    twice_distance = abs(2 * seat - (row_len - 1))
    restricted = straight and not upper and row == 0 and twice_distance <= 5
    tenths = 10 * (stand_view_tenths * 2 + adjustments[row]) - 3 * twice_distance
    if restricted:
        tenths -= 10 * RESTRICTED_PENALTY
    rounded = (tenths + 5) // 10  # floor division: half up, also below zero
    return ViewScore(max(0, min(100, rounded)), restricted)


# --- computed show status ----------------------------------------------------


class ShowStatus(StrEnum):
    QUEUE = "queue"
    ON_SALE = "on_sale"
    FILLING_FAST = "filling_fast"
    OPENS_AT = "opens_at"
    SOLD_OUT = "sold_out"


def show_status(
    *,
    now: datetime,
    sale_opens_at: datetime | None,
    seats_left: int,
    seats_total: int,
    waiting_room_on: bool,
) -> ShowStatus:
    """What the matches list shows for a show. The first rule that fits wins:

    1. the sale has not opened yet            -> opens_at
    2. no seats left                          -> sold_out
    3. the waiting room is on                 -> queue
    4. 20% or fewer of the seats are left     -> filling_fast
    5. otherwise                              -> on_sale

    `seats_left` does not subtract holds (they live in Redis).
    """
    if sale_opens_at is not None and now < sale_opens_at:
        return ShowStatus.OPENS_AT
    if seats_left <= 0:
        return ShowStatus.SOLD_OUT
    if waiting_room_on:
        return ShowStatus.QUEUE
    if seats_left * 5 <= seats_total:
        return ShowStatus.FILLING_FAST
    return ShowStatus.ON_SALE
