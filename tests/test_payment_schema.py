"""The payment rules Postgres itself enforces (migration d7a1f3c9b240)."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.test_schema_constraints import (
    assert_rejected,
    make_hold,
    make_payment,
    make_seat,
    make_show,
)

INSERT_ATTEMPT = "INSERT INTO payment_attempts (payment_id, status) VALUES (:p, :st)"


async def new_payment(conn: AsyncConnection) -> uuid.UUID:
    show = await make_show(conn)
    hold = await make_hold(conn, show, [await make_seat(conn, show)])
    return await make_payment(conn, hold)


@pytest.mark.parametrize(
    ("status", "index"),
    [
        ("pending", "uq_payment_attempts_one_pending"),
        ("succeeded", "uq_payment_attempts_one_succeeded"),
    ],
)
async def test_a_payment_has_at_most_one_attempt_in_this_state(
    conn: AsyncConnection, status: str, index: str
):
    payment = await new_payment(conn)
    await conn.execute(text(INSERT_ATTEMPT), {"p": payment, "st": status})

    await assert_rejected(conn, index, INSERT_ATTEMPT, p=payment, st=status)


async def test_a_payment_may_have_many_failed_attempts(conn: AsyncConnection):
    payment = await new_payment(conn)

    for _ in range(3):
        await conn.execute(text(INSERT_ATTEMPT), {"p": payment, "st": "failed"})


async def test_invalid_attempt_status_fails(conn: AsyncConnection):
    payment = await new_payment(conn)

    await assert_rejected(
        conn,
        "ck_payment_attempts_status_allowed",
        INSERT_ATTEMPT,
        p=payment,
        st="refunded",
    )


@pytest.mark.parametrize("status", ["awaiting_retry", "needs_refund"])
async def test_new_payment_states_are_allowed(conn: AsyncConnection, status: str):
    payment = await new_payment(conn)

    await conn.execute(
        text("UPDATE payments SET status = :st WHERE id = :p"),
        {"st": status, "p": payment},
    )


async def test_a_webhook_event_id_is_stored_once(conn: AsyncConnection):
    insert = "INSERT INTO processed_webhook_events (event_id) VALUES ('evt_1')"
    await conn.execute(text(insert))

    await assert_rejected(conn, "pk_processed_webhook_events", insert)
