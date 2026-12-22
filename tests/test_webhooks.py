"""POST /webhooks/payments: who is believed, and what a result changes."""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from redis.asyncio import Redis

from app.repositories import outbox as outbox_repo
from app.repositories.holds import seat_key, token_key
from tests.conftest import CommittedShow, build_api, warm_pool
from tests.hold_utils import book_in_postgres, booking_count, run_together
from tests.payment_utils import (
    ALL_IN,
    SECRET,
    attempt_statuses,
    event_body,
    hold_token,
    outbox_rows,
    post_payment,
    scalar,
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


async def status_of(client: httpx.AsyncClient, payment_id: str) -> str:
    return (await client.get(f"/payments/{payment_id}")).json()["status"]


async def events_stored(w: CommittedShow) -> int:
    return await scalar(w, "SELECT count(*) FROM processed_webhook_events")


async def assert_untouched(client, w: CommittedShow, payment_id: str) -> None:
    assert await status_of(client, payment_id) == "pending"
    assert await booking_count(w) == 0
    assert await outbox_rows(w) == []
    assert await events_stored(w) == 0


# --- success -----------------------------------------------------------------


async def test_success_books_every_seat_writes_the_outbox_and_consumes_the_hold(
    api, committed_show: CommittedShow, redis_client: Redis
):
    seats = committed_show.seat_ids[:3]
    started, token, _ = await start_payment(api, committed_show, seats)

    resp = await send_event(api, started["gateway_session_id"], "succeeded")

    assert resp.status_code == 200
    assert resp.json() == {"outcome": "processed"}
    payment = (await api.get(f"/payments/{started['payment_id']}")).json()
    assert payment["status"] == "succeeded"
    assert payment["booking_id"] is not None
    assert [a["status"] for a in payment["attempts"]] == ["succeeded"]
    assert payment["attempts"][0]["finished_at"] is not None
    assert await booking_count(committed_show) == 3
    linked = await scalar(
        committed_show,
        "SELECT count(*) FROM bookings WHERE payment_id = :p AND user_id = 'u1'",
        p=started["payment_id"],
    )
    assert linked == 3
    [event] = await outbox_rows(committed_show)
    assert (event.aggregate, event.event_type) == ("booking", "booking.confirmed")
    assert event.published_at is None
    assert event.payload["payment_id"] == started["payment_id"]
    assert event.payload["seat_ids"] == seats
    assert len(event.payload["booking_ids"]) == 3
    assert await redis_client.exists(token_key(token)) == 0
    hold_status = await scalar(
        committed_show, "SELECT status FROM holds WHERE token = :t", t=token
    )
    assert hold_status == "consumed"


async def test_twenty_identical_events_at_once_book_once(
    api, committed_show: CommittedShow
):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:2]
    )
    body = event_body(started["gateway_session_id"], "succeeded", "evt_same")
    headers = signed(body)
    await warm_pool(committed_show.engine)

    responses = await run_together(
        [
            lambda: api.post("/webhooks/payments", content=body, headers=headers)
            for _ in range(20)
        ]
    )

    assert [r.status_code for r in responses] == [200] * 20
    assert sorted(r.json()["outcome"] for r in responses) == (
        ["duplicate"] * 19 + ["processed"]
    )
    assert await booking_count(committed_show) == 2
    assert len(await outbox_rows(committed_show)) == 1


@pytest.mark.parametrize("outcome", ["succeeded", "failed"])
async def test_a_second_event_about_a_finished_attempt_changes_nothing(
    api, committed_show: CommittedShow, outcome: str
):
    # A new event id, so only the attempt's state can stop it. The "failed"
    # case is a late failure arriving after the success.
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:2]
    )
    await send_event(api, started["gateway_session_id"], "succeeded")

    resp = await send_event(api, started["gateway_session_id"], outcome)

    assert resp.status_code == 200
    assert resp.json() == {"outcome": "ignored"}
    assert await status_of(api, started["payment_id"]) == "succeeded"
    assert await attempt_statuses(committed_show, started["payment_id"]) == [
        "succeeded"
    ]
    assert await booking_count(committed_show) == 2
    assert len(await outbox_rows(committed_show)) == 1


# --- failure and retry -------------------------------------------------------


async def test_failure_waits_for_a_retry_and_leaves_the_hold_running(
    api, committed_show: CommittedShow, redis_client: Redis
):
    seats = committed_show.seat_ids[:2]
    started, token, _ = await start_payment(api, committed_show, seats)
    ttl_before = await redis_client.pexpiretime(token_key(token))

    resp = await send_event(api, started["gateway_session_id"], "failed")

    assert resp.status_code == 200
    assert await status_of(api, started["payment_id"]) == "awaiting_retry"
    assert await attempt_statuses(committed_show, started["payment_id"]) == ["failed"]
    assert await booking_count(committed_show) == 0
    assert await outbox_rows(committed_show) == []
    assert await redis_client.pexpiretime(token_key(token)) == ttl_before
    assert await redis_client.get(seat_key(committed_show.show_id, seats[0])) == (
        token.encode()
    )


async def test_retry_adds_an_attempt_to_the_same_payment(
    api, committed_show: CommittedShow
):
    started, token, key = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )
    await send_event(api, started["gateway_session_id"], "failed")

    retry = await post_payment(api, token, key)

    assert retry.status_code == 201
    assert retry.json()["payment_id"] == started["payment_id"]
    assert retry.json()["gateway_session_id"] != started["gateway_session_id"]
    assert retry.json()["amount_paise"] == ALL_IN
    assert await status_of(api, started["payment_id"]) == "pending"
    assert await attempt_statuses(committed_show, started["payment_id"]) == [
        "failed",
        "pending",
    ]


async def test_concurrent_retries_add_only_one_attempt(
    api, committed_show: CommittedShow
):
    started, token, key = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )
    await send_event(api, started["gateway_session_id"], "failed")
    await warm_pool(committed_show.engine)

    responses = await run_together(
        [lambda: post_payment(api, token, key) for _ in range(20)]
    )

    assert [r.status_code for r in responses] == [201] * 20
    assert len({r.text for r in responses}) == 1
    assert await attempt_statuses(committed_show, started["payment_id"]) == [
        "failed",
        "pending",
    ]


async def test_retry_after_the_hold_is_gone_is_410(api, committed_show: CommittedShow):
    started, token, key = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )
    await send_event(api, started["gateway_session_id"], "failed")
    await api.delete(f"/holds/{token}")

    resp = await post_payment(api, token, key)

    assert resp.status_code == 410
    assert await status_of(api, started["payment_id"]) == "awaiting_retry"
    assert await attempt_statuses(committed_show, started["payment_id"]) == ["failed"]


async def test_fail_retry_succeed_then_replay_everything_books_once(
    api, committed_show: CommittedShow
):
    seats = committed_show.seat_ids[:2]
    started, token, key = await start_payment(api, committed_show, seats)
    first = started["gateway_session_id"]
    await send_event(api, first, "failed", "evt_fail")
    second = (await post_payment(api, token, key)).json()["gateway_session_id"]
    await send_event(api, second, "succeeded", "evt_ok")

    # Everything again: the two events, a late success for the failed attempt,
    # and the client's own retry.
    await send_event(api, first, "failed", "evt_fail")
    await send_event(api, second, "succeeded", "evt_ok")
    await send_event(api, first, "succeeded", "evt_late")
    replay = await post_payment(api, token, key)

    assert replay.json()["gateway_session_id"] == second
    # The late success means the first try was charged too: flagged for refund.
    assert await attempt_statuses(committed_show, started["payment_id"]) == [
        "needs_refund",
        "succeeded",
    ]
    assert await booking_count(committed_show) == 2
    assert len(await outbox_rows(committed_show)) == 1


# --- the hold ran out, or somebody else got the seat -------------------------


async def test_hold_expired_before_the_webhook_but_seats_free_still_books(
    committed_show: CommittedShow, redis_client: Redis
):
    async with build_api(
        committed_show,
        redis=redis_client,
        webhook_secret=SECRET,
        hold_ttl_seconds=1,
    ) as client:
        started, token, _ = await start_payment(
            client, committed_show, committed_show.seat_ids[:2]
        )
        await asyncio.sleep(1.2)
        assert await redis_client.exists(token_key(token)) == 0

        await send_event(client, started["gateway_session_id"], "succeeded")

        assert await status_of(client, started["payment_id"]) == "succeeded"
    assert await booking_count(committed_show) == 2


async def test_a_seat_booked_meanwhile_needs_a_refund_and_books_nothing(
    api, committed_show: CommittedShow
):
    seats = committed_show.seat_ids[:2]
    started, _, _ = await start_payment(api, committed_show, seats)
    await book_in_postgres(committed_show, seats[1], user="someone-else")

    resp = await send_event(api, started["gateway_session_id"], "succeeded")

    assert resp.status_code == 200
    payment = (await api.get(f"/payments/{started['payment_id']}")).json()
    assert payment["status"] == "needs_refund"
    assert payment["booking_id"] is None
    # The gateway did take the money, so the attempt itself succeeded.
    assert [a["status"] for a in payment["attempts"]] == ["succeeded"]
    assert await booking_count(committed_show) == 1  # only the other user's
    assert await outbox_rows(committed_show) == []


async def test_a_seat_now_held_by_someone_else_needs_a_refund(
    api, committed_show: CommittedShow
):
    seats = committed_show.seat_ids[:2]
    started, token, _ = await start_payment(api, committed_show, seats)
    await api.delete(f"/holds/{token}")
    other = await hold_token(api, committed_show, seats[1:], user="u2")

    await send_event(api, started["gateway_session_id"], "succeeded")

    assert await status_of(api, started["payment_id"]) == "needs_refund"
    assert await booking_count(committed_show) == 0
    assert other  # their hold is left alone:
    assert (await post_payment(api, other)).status_code == 201


# --- atomicity ---------------------------------------------------------------


async def test_a_failed_outbox_write_commits_nothing_and_redelivery_works(
    api, committed_show: CommittedShow, monkeypatch: pytest.MonkeyPatch
):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:2]
    )
    attempt = started["gateway_session_id"]

    async def broken(*args, **kwargs):
        raise RuntimeError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(outbox_repo, "add_event", broken)
        failed = await send_event(api, attempt, "succeeded", "evt_retry_me")

    assert failed.status_code == 500
    await assert_untouched(api, committed_show, started["payment_id"])

    again = await send_event(api, attempt, "succeeded", "evt_retry_me")

    assert again.json() == {"outcome": "processed"}
    assert await booking_count(committed_show) == 2
    assert len(await outbox_rows(committed_show)) == 1


# --- security ----------------------------------------------------------------


def _bad_signature(body: bytes) -> tuple[bytes, dict]:
    return body, signed(body, secret="not-the-secret")


def _tampered_body(body: bytes) -> tuple[bytes, dict]:
    return body.replace(b"payment.succeeded", b"payment.failed"), signed(body)


def _no_signature(body: bytes) -> tuple[bytes, dict]:
    headers = signed(body)
    del headers["X-Webhook-Signature"]
    return body, headers


def _no_timestamp(body: bytes) -> tuple[bytes, dict]:
    headers = signed(body)
    del headers["X-Webhook-Timestamp"]
    return body, headers


def _timestamp_swapped(body: bytes) -> tuple[bytes, dict]:
    # An old signature with a fresh timestamp pasted on.
    headers = signed(body, timestamp=int(time.time()) - 3600)
    headers["X-Webhook-Timestamp"] = str(int(time.time()))
    return body, headers


def _old_replay(body: bytes) -> tuple[bytes, dict]:
    return body, signed(body, timestamp=int(time.time()) - 301)


def _from_the_future(body: bytes) -> tuple[bytes, dict]:
    return body, signed(body, timestamp=int(time.time()) + 310)


@pytest.mark.parametrize(
    "forge",
    [
        _bad_signature,
        _tampered_body,
        _no_signature,
        _no_timestamp,
        _timestamp_swapped,
        _old_replay,
        _from_the_future,
    ],
)
async def test_an_untrusted_webhook_is_401_and_changes_nothing(
    api, committed_show: CommittedShow, forge
):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )
    body, headers = forge(event_body(started["gateway_session_id"], "succeeded"))

    resp = await api.post("/webhooks/payments", content=body, headers=headers)

    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_signature"
    await assert_untouched(api, committed_show, started["payment_id"])


async def test_a_timestamp_just_inside_the_tolerance_is_accepted(
    api, committed_show: CommittedShow
):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )

    resp = await send_event(
        api,
        started["gateway_session_id"],
        "succeeded",
        timestamp=int(time.time()) - 290,
    )

    assert resp.status_code == 200


@pytest.mark.parametrize("secret", [None, ""])
async def test_without_a_secret_the_webhook_is_503(
    committed_show: CommittedShow, redis_client: Redis, secret: str | None
):
    async with build_api(
        committed_show, redis=redis_client, webhook_secret=secret
    ) as client:
        body = event_body(str(uuid.uuid4()), "succeeded")
        resp = await client.post(
            "/webhooks/payments", content=body, headers=signed(body, secret="")
        )

    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "payments_not_configured"


async def test_an_unknown_attempt_is_404_and_the_event_is_not_stored(
    api, committed_show: CommittedShow
):
    resp = await send_event(api, str(uuid.uuid4()), "succeeded", "evt_unknown")

    assert resp.status_code == 404
    assert await events_stored(committed_show) == 0


async def test_a_signed_but_malformed_body_is_422(api):
    body = b'{"event_id": "evt_1"}'

    resp = await api.post("/webhooks/payments", content=body, headers=signed(body))

    assert resp.status_code == 422
