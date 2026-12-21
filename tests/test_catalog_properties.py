"""Property tests (Hypothesis) for the pure catalogue rules."""

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.services.catalog import ShowStatus, booking_fee, show_status, view_score

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

prices = st.integers(min_value=0, max_value=10**9)
bps = st.integers(min_value=0, max_value=10_000)


@given(price=prices, fee_bps=bps)
def test_the_fee_is_never_negative_and_never_more_than_the_price(price, fee_bps):
    fee = booking_fee(price, fee_bps)

    assert 0 <= fee <= price


@given(price=prices, fee_bps=bps)
def test_the_fee_is_within_half_a_paisa_of_the_exact_value(price, fee_bps):
    fee = booking_fee(price, fee_bps)

    # |fee - price x bps / 10000| <= 1/2, checked with integers.
    assert abs(fee * 10_000 - price * fee_bps) <= 5_000


@given(a=prices, b=prices, fee_bps=bps)
def test_a_dearer_seat_never_has_a_smaller_fee(a, b, fee_bps):
    low, high = sorted((a, b))

    assert booking_fee(low, fee_bps) <= booking_fee(high, fee_bps)


@given(
    stand_view_tenths=st.integers(0, 50),
    upper=st.booleans(),
    straight=st.booleans(),
    row=st.integers(0, 4),
    row_len=st.integers(1, 30),
    data=st.data(),
)
def test_the_view_score_is_always_between_0_and_100(
    stand_view_tenths, upper, straight, row, row_len, data
):
    seat = data.draw(st.integers(0, row_len - 1))

    result = view_score(
        stand_view_tenths=stand_view_tenths,
        upper=upper,
        straight=straight,
        row=row,
        seat=seat,
        row_len=row_len,
    )

    assert 0 <= result.score <= 100
    assert isinstance(result.score, int)


@given(
    stand_view_tenths=st.integers(0, 50),
    upper=st.booleans(),
    straight=st.booleans(),
    row=st.integers(0, 4),
    row_len=st.integers(1, 30),
    data=st.data(),
)
def test_restricted_seats_only_exist_in_lower_straight_row_a(
    stand_view_tenths, upper, straight, row, row_len, data
):
    seat = data.draw(st.integers(0, row_len - 1))

    result = view_score(
        stand_view_tenths=stand_view_tenths,
        upper=upper,
        straight=straight,
        row=row,
        seat=seat,
        row_len=row_len,
    )

    if result.restricted:
        assert straight and not upper and row == 0


@given(
    stand_view_tenths=st.integers(0, 50),
    row_len=st.integers(1, 30),
    data=st.data(),
)
def test_a_seat_nearer_the_centre_never_scores_lower_in_the_same_row(
    stand_view_tenths, row_len, data
):
    a = data.draw(st.integers(0, row_len - 1))
    b = data.draw(st.integers(0, row_len - 1))
    near, far = sorted((a, b), key=lambda i: abs(2 * i - (row_len - 1)))

    def score(seat: int) -> int:
        # An angled block, so restriction cannot interfere with the comparison.
        return view_score(
            stand_view_tenths=stand_view_tenths,
            upper=False,
            straight=False,
            row=2,
            seat=seat,
            row_len=row_len,
        ).score

    assert score(near) >= score(far)


@given(
    left=st.integers(0, 1000),
    total=st.integers(0, 1000),
    on=st.booleans(),
    opens_in=st.one_of(st.none(), st.integers(-10_000, 10_000)),
)
def test_the_status_is_always_one_of_the_five_and_sold_out_wins_when_open(
    left, total, on, opens_in
):
    opens_at = None if opens_in is None else NOW + timedelta(seconds=opens_in)

    result = show_status(
        now=NOW,
        sale_opens_at=opens_at,
        seats_left=left,
        seats_total=total,
        waiting_room_on=on,
    )

    assert result in set(ShowStatus)
    sale_open = opens_at is None or opens_at <= NOW
    if sale_open and left == 0:
        assert result == ShowStatus.SOLD_OUT
    if not sale_open:
        assert result == ShowStatus.OPENS_AT
