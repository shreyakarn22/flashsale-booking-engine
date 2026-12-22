"""Stuck payments, and success webhooks that arrive late or twice."""

from collections.abc import AsyncIterator

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.workers.sweeper import sweep
from tests.conftest import CommittedShow, build_api
from tests.hold_utils import book_in_postgres, booking_count
from tests.payment_utils import (
    SECRET,
    attempt_statuses,
    event_body,
    outbox_rows,
    post_payment,
    send_event,
    signed,
    start_payment,
)


@pytest.fixture
async def api(
    committed_show: CommittedShow, redis_client: Redis
) -> AsyncIterator[httpx.AsyncClient]:
    async with build_api(
        committed_show, redis=redis_client, webhook_secret=SECRET
    ) as c:
        yield c


async def age(w: CommittedShow, attempt_id: str, seconds: int) -> None:
    async with w.engine.begin() as c:
        await c.execute(
            text(
                "UPDATE payment_attempts SET created_at = "
                "clock_timestamp() - make_interval(secs => :s) WHERE id = :id"
            ),
            {"s": seconds, "id": attempt_id},
        )


async def run_sweep(w: CommittedShow, timeout: float = 120.0) -> int:
    sessions = async_sessionmaker(w.engine, expire_on_commit=False)
    return await sweep(sessions, timeout_seconds=timeout)


async def payment(api, started: dict) -> dict:
    return (await api.get(f"/payments/{started['payment_id']}")).json()


async def timed_out(api, w: CommittedShow) -> tuple[dict, str, str]:
    """Start paying for two seats and let the sweeper give up on the attempt."""
    started, token, key = await start_payment(api, w, w.seat_ids[:2])
    await age(w, started["gateway_session_id"], 121)
    assert await run_sweep(w) == 1
    return started, token, key


# --- the sweeper -------------------------------------------------------------


@pytest.mark.parametrize(
    ("age_seconds", "swept", "payment_status", "attempt"),
    [(115, 0, "pending", "pending"), (121, 1, "awaiting_retry", "failed")],
)
async def test_only_attempts_older_than_the_timeout_are_failed(
    api, committed_show, age_seconds, swept, payment_status, attempt
):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:2]
    )
    await age(committed_show, started["gateway_session_id"], age_seconds)

    assert await run_sweep(committed_show) == swept

    body = await payment(api, started)
    assert body["status"] == payment_status
    assert [a["status"] for a in body["attempts"]] == [attempt]


async def test_the_timeout_comes_from_the_argument(api, committed_show):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:2]
    )
    await age(committed_show, started["gateway_session_id"], 30)

    assert await run_sweep(committed_show, timeout=20) == 1


async def test_a_finished_payment_is_left_alone(api, committed_show):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:2]
    )
    await send_event(api, started["gateway_session_id"], "succeeded")
    await age(committed_show, started["gateway_session_id"], 500)

    assert await run_sweep(committed_show) == 0
    assert (await payment(api, started))["status"] == "succeeded"


async def test_the_user_can_retry_after_a_timeout(api, committed_show):
    started, token, key = await timed_out(api, committed_show)

    retry = await post_payment(api, token, key)

    assert retry.status_code == 201
    assert retry.json()["gateway_session_id"] != started["gateway_session_id"]


# --- late success ------------------------------------------------------------


async def test_a_success_after_the_timeout_books(api, committed_show):
    started, _, _ = await timed_out(api, committed_show)

    resp = await send_event(api, started["gateway_session_id"], "succeeded")

    assert resp.json() == {"outcome": "processed"}
    body = await payment(api, started)
    assert body["status"] == "succeeded"
    assert [a["status"] for a in body["attempts"]] == ["succeeded"]
    assert await booking_count(committed_show) == 2
    assert len(await outbox_rows(committed_show)) == 1


async def test_a_success_after_the_timeout_with_a_seat_gone_needs_a_refund(
    api, committed_show
):
    started, _, _ = await timed_out(api, committed_show)
    await book_in_postgres(committed_show, committed_show.seat_ids[1])

    await send_event(api, started["gateway_session_id"], "succeeded")

    assert (await payment(api, started))["status"] == "needs_refund"
    assert await booking_count(committed_show) == 1


async def test_a_failure_after_the_timeout_is_ignored(api, committed_show):
    started, _, _ = await timed_out(api, committed_show)

    resp = await send_event(api, started["gateway_session_id"], "failed")

    assert resp.json() == {"outcome": "ignored"}


async def test_a_late_success_closes_the_newer_open_attempt(api, committed_show):
    started, token, key = await timed_out(api, committed_show)
    await post_payment(api, token, key)  # attempt 2 is now pending

    await send_event(api, started["gateway_session_id"], "succeeded")

    assert await attempt_statuses(committed_show, started["payment_id"]) == [
        "succeeded",
        "failed",
    ]
    assert (await payment(api, started))["status"] == "succeeded"


# --- charged twice -----------------------------------------------------------


@pytest.mark.parametrize("first_to_succeed", [0, 1])
async def test_the_second_success_marks_that_attempt_needs_refund(
    api, committed_show, first_to_succeed
):
    started, token, key = await timed_out(api, committed_show)
    retry = (await post_payment(api, token, key)).json()
    attempts = [started["gateway_session_id"], retry["gateway_session_id"]]
    second = 1 - first_to_succeed
    await send_event(api, attempts[first_to_succeed], "succeeded")

    body = event_body(attempts[second], "succeeded", "evt_twice")
    responses = [
        await api.post("/webhooks/payments", content=body, headers=signed(body))
        for _ in range(2)
    ]

    assert [r.json()["outcome"] for r in responses] == ["processed", "duplicate"]
    result = await payment(api, started)
    assert result["status"] == "succeeded"  # the order itself is fine
    statuses = [a["status"] for a in result["attempts"]]
    assert statuses[first_to_succeed] == "succeeded"
    assert statuses[second] == "needs_refund"
    assert await booking_count(committed_show) == 2
    assert len(await outbox_rows(committed_show)) == 1
