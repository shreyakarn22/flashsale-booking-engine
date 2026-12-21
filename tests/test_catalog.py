"""Pure functions: booking fee, view score, computed show status. No database."""

from datetime import UTC, datetime, timedelta

import pytest

from app.services.catalog import ShowStatus, booking_fee, show_status, view_score

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


# --- booking_fee -------------------------------------------------------------


@pytest.mark.parametrize(
    ("price", "bps", "fee"),
    [
        (695_000, 1000, 69_500),  # 10% of a whole-rupee price is exact
        (12_345, 1000, 1_235),  # 1234.5 rounds half UP
        (12_344, 1000, 1_234),  # 1234.4 rounds down
        (12_346, 1000, 1_235),  # 1234.6 rounds up
        (12_345, 0, 0),
        (0, 1000, 0),
        (100_000, 10_000, 100_000),  # a 100% fee
    ],
)
def test_booking_fee_rounds_half_up_in_integer_paise(price, bps, fee):
    assert booking_fee(price, bps) == fee


def test_booking_fee_returns_an_int():
    assert isinstance(booking_fee(12_345, 1000), int)


# --- view_score --------------------------------------------------------------


def score(**kw):
    """Defaults: a plain lower block, stand view 4.0, row C, 9-seat row."""
    args = dict(
        stand_view_tenths=40, upper=False, straight=False, row=2, seat=4, row_len=9
    )
    return view_score(**{**args, **kw})


def test_a_centre_seat_scores_stand_view_times_20_plus_row_adjustment():
    # 4.0 x 20 = 80; row C of a lower block adds 0; seat 4 of 9 is the centre.
    assert score().score == 80


def test_the_score_drops_0_6_per_seat_from_the_row_centre():
    # Seat 0 of 9 is 4 seats from the centre: 80 - 2.4 = 77.6 -> 78.
    assert score(seat=0).score == 78


def test_a_half_point_rounds_up_not_to_even():
    # Seat 7 of 10 is 2.5 from the centre: 80 - 1.5 = 78.5. Round half up gives
    # 79 (JavaScript Math.round, like the prototype); Python's round gives 78.
    assert score(seat=7, row_len=10).score == 79


@pytest.mark.parametrize(
    ("upper", "row", "adj"),
    [
        (False, 0, -6),
        (False, 1, -3),
        (False, 2, 0),
        (False, 3, 2),
        (False, 4, 2),
        (True, 0, 3),
        (True, 1, 2),
        (True, 2, 1),
        (True, 3, 0),
        (True, 4, -1),
    ],
)
def test_row_adjustments(upper, row, adj):
    # Odd row length so the centre seat has no distance penalty.
    assert score(upper=upper, row=row, seat=3, row_len=7).score == 80 + adj


def test_restricted_seats_are_the_middle_of_row_a_in_lower_straight_blocks():
    # North Pavilion lower, 7 seats in row A, view 4.8. Seats within 2.5 of the
    # centre (index 3) are 1..5; 0 and 6 are not.
    flags = [
        score(stand_view_tenths=48, straight=True, row=0, seat=i, row_len=7).restricted
        for i in range(7)
    ]
    assert flags == [False, True, True, True, True, True, False]


def test_restricted_seats_lose_35_points():
    centre = score(stand_view_tenths=48, straight=True, row=0, seat=3, row_len=7)
    assert centre == (55, True)  # 96 - 6 - 0 - 35
    edge = score(stand_view_tenths=48, straight=True, row=0, seat=0, row_len=7)
    assert edge == (88, False)  # 96 - 6 - 1.8 = 88.2


@pytest.mark.parametrize(
    "kw",
    [
        {"straight": False},  # angled block
        {"upper": True},  # upper tier
        {"row": 1},  # not the front row
    ],
)
def test_other_seats_are_never_restricted(kw):
    base = dict(stand_view_tenths=48, straight=True, row=0, seat=3, row_len=7)
    assert view_score(**{**base, "upper": False, **kw}).restricted is False


def test_the_score_is_clamped_to_0_and_100():
    assert score(stand_view_tenths=50, upper=True, row=0, seat=4).score == 100  # 103
    low = score(stand_view_tenths=10, straight=True, row=0, seat=4, row_len=9)
    assert low.score == 0  # 20 - 6 - 35 is negative


# --- show_status -------------------------------------------------------------


def status(**kw):
    args = dict(
        now=NOW,
        sale_opens_at=None,
        seats_left=300,
        seats_total=500,
        waiting_room_on=False,
    )
    return show_status(**{**args, **kw})


def test_a_normal_show_is_on_sale():
    assert status() == ShowStatus.ON_SALE == "on_sale"


def test_the_waiting_room_makes_it_a_queue():
    assert status(waiting_room_on=True) == "queue"


def test_a_sale_that_has_not_opened_is_opens_at():
    assert status(sale_opens_at=NOW + timedelta(seconds=1)) == "opens_at"


def test_a_sale_that_opens_exactly_now_is_open():
    assert status(sale_opens_at=NOW) == "on_sale"


def test_no_seats_left_is_sold_out_even_with_the_waiting_room_on():
    assert status(seats_left=0, waiting_room_on=True) == "sold_out"


def test_opens_at_wins_over_the_waiting_room_and_sold_out():
    later = NOW + timedelta(hours=1)
    assert status(sale_opens_at=later, waiting_room_on=True) == "opens_at"
    assert status(sale_opens_at=later, seats_left=0) == "opens_at"


@pytest.mark.parametrize(
    ("left", "expected"),
    [(101, "on_sale"), (100, "filling_fast"), (1, "filling_fast")],
)
def test_filling_fast_starts_at_20_percent_left(left, expected):
    assert status(seats_left=left) == expected


def test_the_waiting_room_wins_over_filling_fast():
    assert status(seats_left=50, waiting_room_on=True) == "queue"


def test_a_show_with_no_seats_is_sold_out():
    assert status(seats_left=0, seats_total=0) == "sold_out"
