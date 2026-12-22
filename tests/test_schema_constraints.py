"""The booking rules must hold in Postgres itself, not just in Python.

Each test builds rows with raw SQL against a database created by the real
Alembic migration, then tries to break one rule. We match on the constraint
*name* in the error, so a test cannot pass because of some other failure
(for example a NOT NULL error).
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection


async def assert_rejected(
    conn: AsyncConnection, constraint: str, sql: str, **params: object
) -> None:
    """Run `sql` and expect Postgres to reject it with this constraint."""
    with pytest.raises(IntegrityError, match=constraint):
        # A SAVEPOINT, so the failed statement does not poison the test's
        # outer transaction.
        async with conn.begin_nested():
            await conn.execute(text(sql), params)


async def make_show(conn: AsyncConnection) -> int:
    venue_id = (
        await conn.execute(
            text("INSERT INTO venues (name) VALUES ('Wankhede') RETURNING id")
        )
    ).scalar_one()
    return (
        await conn.execute(
            text(
                "INSERT INTO shows (venue_id, name, starts_at) "
                "VALUES (:v, 'IPL final', :t) RETURNING id"
            ),
            {"v": venue_id, "t": datetime.now(UTC) + timedelta(days=30)},
        )
    ).scalar_one()


async def make_seat(
    conn: AsyncConnection, show_id: int, seat_no: str = "A1", price: int = 250_000
) -> int:
    return (
        await conn.execute(
            text(
                "INSERT INTO seats (show_id, seat_no, tier, price_paise) "
                "VALUES (:s, :n, 'gold', :p) RETURNING id"
            ),
            {"s": show_id, "n": seat_no, "p": price},
        )
    ).scalar_one()


async def make_hold(
    conn: AsyncConnection, show_id: int, seat_ids: list[int]
) -> uuid.UUID:
    return (
        await conn.execute(
            text(
                "INSERT INTO holds (show_id, seat_ids, user_id, token, expires_at) "
                "VALUES (:s, :seats, 'u1', :tok, :exp) RETURNING id"
            ),
            {
                "s": show_id,
                "seats": seat_ids,
                "tok": uuid.uuid4().hex,
                "exp": datetime.now(UTC) + timedelta(minutes=5),
            },
        )
    ).scalar_one()


async def make_payment(
    conn: AsyncConnection, hold_id: uuid.UUID, key: str = "key-1"
) -> uuid.UUID:
    return (
        await conn.execute(
            text(
                "INSERT INTO payments (hold_id, amount_paise, idempotency_key) "
                "VALUES (:h, 250000, :k) RETURNING id"
            ),
            {"h": hold_id, "k": key},
        )
    ).scalar_one()


INSERT_BOOKING = (
    "INSERT INTO bookings (show_id, seat_id, user_id, payment_id) "
    "VALUES (:show, :seat, :user, :pay)"
)


# --- the rules from the acceptance list -------------------------------------


async def test_second_booking_for_same_show_and_seat_fails(conn: AsyncConnection):
    show = await make_show(conn)
    seat = await make_seat(conn, show)
    await conn.execute(
        text(INSERT_BOOKING), {"show": show, "seat": seat, "user": "u1", "pay": None}
    )

    await assert_rejected(
        conn,
        "uq_bookings_show_id_seat_id",
        INSERT_BOOKING,
        show=show,
        seat=seat,
        user="u2",
        pay=None,
    )


async def test_duplicate_payment_idempotency_key_fails(conn: AsyncConnection):
    show = await make_show(conn)
    hold = await make_hold(conn, show, [await make_seat(conn, show)])
    await make_payment(conn, hold, key="same-key")

    await assert_rejected(
        conn,
        "uq_payments_idempotency_key",
        "INSERT INTO payments (hold_id, amount_paise, idempotency_key) "
        "VALUES (:h, 100, 'same-key')",
        h=hold,
    )


INSERT_KEY = (
    "INSERT INTO idempotency_keys (user_id, key, request_hash) VALUES (:u, :k, 'h')"
)


async def test_duplicate_idempotency_key_for_same_user_fails(conn: AsyncConnection):
    await conn.execute(text(INSERT_KEY), {"u": "u1", "k": "k1"})

    await assert_rejected(conn, "pk_idempotency_keys", INSERT_KEY, u="u1", k="k1")


async def test_same_idempotency_key_for_different_users_is_allowed(
    conn: AsyncConnection,
):
    await conn.execute(text(INSERT_KEY), {"u": "u1", "k": "k1"})
    await conn.execute(text(INSERT_KEY), {"u": "u2", "k": "k1"})


async def test_empty_or_oversized_idempotency_key_fails(conn: AsyncConnection):
    for bad_key in ("", "x" * 256):
        await assert_rejected(
            conn, "ck_idempotency_keys_key_length", INSERT_KEY, u="u1", k=bad_key
        )


async def test_negative_seat_price_fails(conn: AsyncConnection):
    show = await make_show(conn)

    await assert_rejected(
        conn,
        "ck_seats_price_paise_non_negative",
        "INSERT INTO seats (show_id, seat_no, tier, price_paise) "
        "VALUES (:s, 'A1', 'gold', -1)",
        s=show,
    )


async def test_negative_payment_amount_fails(conn: AsyncConnection):
    show = await make_show(conn)
    hold = await make_hold(conn, show, [await make_seat(conn, show)])

    await assert_rejected(
        conn,
        "ck_payments_amount_paise_non_negative",
        "INSERT INTO payments (hold_id, amount_paise, idempotency_key) "
        "VALUES (:h, -1, 'k')",
        h=hold,
    )


# --- allowed status values ---------------------------------------------------

PAYMENT_STATUSES = ["created", "pending", "succeeded", "failed"]
HOLD_STATUSES = ["active", "consumed", "released", "expired"]


async def test_invalid_payment_status_fails(conn: AsyncConnection):
    show = await make_show(conn)
    hold = await make_hold(conn, show, [await make_seat(conn, show)])

    await assert_rejected(
        conn,
        "ck_payments_status_allowed",
        "INSERT INTO payments (hold_id, amount_paise, idempotency_key, status) "
        "VALUES (:h, 100, 'k', 'refunded')",
        h=hold,
    )


async def test_invalid_hold_status_fails(conn: AsyncConnection):
    show = await make_show(conn)

    await assert_rejected(
        conn,
        "ck_holds_status_allowed",
        "INSERT INTO holds (show_id, seat_ids, user_id, token, expires_at, status) "
        "VALUES (:s, '{}', 'u', 't', now(), 'paid')",
        s=show,
    )


async def test_invalid_booking_status_fails(conn: AsyncConnection):
    show = await make_show(conn)
    seat = await make_seat(conn, show)

    await assert_rejected(
        conn,
        "ck_bookings_status_allowed",
        "INSERT INTO bookings (show_id, seat_id, user_id, status) "
        "VALUES (:s, :seat, 'u', 'cancelled')",
        s=show,
        seat=seat,
    )


@pytest.mark.parametrize("status", PAYMENT_STATUSES)
async def test_every_payment_state_in_the_spec_is_allowed(
    conn: AsyncConnection, status: str
):
    show = await make_show(conn)
    hold = await make_hold(conn, show, [await make_seat(conn, show)])

    await conn.execute(
        text(
            "INSERT INTO payments (hold_id, amount_paise, idempotency_key, status) "
            "VALUES (:h, 100, 'k', :st)"
        ),
        {"h": hold, "st": status},
    )


@pytest.mark.parametrize("status", HOLD_STATUSES)
async def test_every_hold_state_is_allowed(conn: AsyncConnection, status: str):
    show = await make_show(conn)

    await conn.execute(
        text(
            "INSERT INTO holds (show_id, seat_ids, user_id, token, expires_at, status) "
            "VALUES (:s, '{}', 'u', 't', now(), :st)"
        ),
        {"s": show, "st": status},
    )


# --- foreign keys and the other uniqueness rules ----------------------------


async def test_booking_seat_must_belong_to_the_bookings_show(conn: AsyncConnection):
    show_a = await make_show(conn)
    show_b = await make_show(conn)
    seat_of_b = await make_seat(conn, show_b)

    await assert_rejected(
        conn,
        "fk_bookings_show_id_seat_id_seats",
        INSERT_BOOKING,
        show=show_a,
        seat=seat_of_b,
        user="u1",
        pay=None,
    )


async def test_booking_without_payment_is_allowed(conn: AsyncConnection):
    # Monday/Tuesday bookings commit before payments exist (spec open question 1).
    show = await make_show(conn)
    seat = await make_seat(conn, show)

    await conn.execute(
        text(INSERT_BOOKING), {"show": show, "seat": seat, "user": "u1", "pay": None}
    )


async def test_booking_with_payment_is_allowed(conn: AsyncConnection):
    show = await make_show(conn)
    seat = await make_seat(conn, show)
    payment = await make_payment(conn, await make_hold(conn, show, [seat]))

    await conn.execute(
        text(INSERT_BOOKING), {"show": show, "seat": seat, "user": "u1", "pay": payment}
    )


async def test_payment_for_unknown_hold_fails(conn: AsyncConnection):
    await assert_rejected(
        conn,
        "fk_payments_hold_id_holds",
        "INSERT INTO payments (hold_id, amount_paise, idempotency_key) "
        "VALUES (:h, 100, 'k')",
        h=uuid.uuid4(),
    )


async def test_several_payments_may_share_one_hold(conn: AsyncConnection):
    # A failed payment can be retried, so hold_id is deliberately not unique.
    show = await make_show(conn)
    hold = await make_hold(conn, show, [await make_seat(conn, show)])

    await make_payment(conn, hold, key="attempt-1")
    await make_payment(conn, hold, key="attempt-2")


async def test_same_seat_number_twice_in_one_show_fails(conn: AsyncConnection):
    show = await make_show(conn)
    await make_seat(conn, show, seat_no="A1")

    await assert_rejected(
        conn,
        "uq_seats_show_id_seat_no",
        "INSERT INTO seats (show_id, seat_no, tier, price_paise) "
        "VALUES (:s, 'A1', 'gold', 100)",
        s=show,
    )


async def test_same_seat_number_in_different_shows_is_allowed(conn: AsyncConnection):
    await make_seat(conn, await make_show(conn), seat_no="A1")
    await make_seat(conn, await make_show(conn), seat_no="A1")


# --- column types -----------------------------------------------------------


async def test_id_columns_are_bigint_or_uuid_as_decided(conn: AsyncConnection):
    # Decision: internal tables use BIGINT identity ids; the tables whose ids
    # appear in URLs use UUIDs. Mapped[int] alone would silently give INTEGER.
    rows = (
        await conn.execute(
            text(
                "SELECT table_name, data_type FROM information_schema.columns "
                "WHERE table_schema = 'public' AND column_name = 'id'"
            )
        )
    ).all()
    id_types = dict(rows)

    assert id_types == {
        "venues": "bigint",
        "shows": "bigint",
        "seats": "bigint",
        "outbox": "bigint",
        "holds": "uuid",
        "bookings": "uuid",
        "payments": "uuid",
        "payment_attempts": "uuid",
    }


async def test_foreign_key_columns_are_bigint_where_they_point_at_bigint_ids(
    conn: AsyncConnection,
):
    rows = (
        await conn.execute(
            text(
                "SELECT table_name, column_name, data_type "
                "FROM information_schema.columns WHERE table_schema = 'public' "
                "AND column_name IN ('venue_id', 'show_id', 'seat_id')"
            )
        )
    ).all()

    assert rows, "expected foreign key columns to exist"
    assert {data_type for _, _, data_type in rows} == {"bigint"}


async def test_every_timestamp_is_timestamptz_and_money_is_bigint(
    conn: AsyncConnection,
):
    rows = (
        await conn.execute(
            text(
                "SELECT table_name, column_name, data_type "
                "FROM information_schema.columns WHERE table_schema = 'public'"
            )
        )
    ).all()
    types = {(t, c): d for t, c, d in rows}

    timestamp_cols = {k: v for k, v in types.items() if k[1].endswith("_at")}
    assert timestamp_cols, "expected *_at columns to exist"
    assert set(timestamp_cols.values()) == {"timestamp with time zone"}

    money_cols = {k: v for k, v in types.items() if k[1].endswith("_paise")}
    assert set(money_cols) == {("seats", "price_paise"), ("payments", "amount_paise")}
    assert set(money_cols.values()) == {"bigint"}
