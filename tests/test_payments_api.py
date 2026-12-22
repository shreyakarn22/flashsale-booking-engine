"""POST /payments and GET /payments/{id}."""

import asyncio
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from redis.asyncio import Redis

from app.repositories import payments as payments_repo
from tests.conftest import CommittedShow, build_api, warm_pool
from tests.hold_utils import book_in_postgres, run_together
from tests.payment_utils import (
    ALL_IN,
    SECRET,
    attempt_statuses,
    hold_token,
    payment_count,
    post_payment,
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


async def test_the_server_computes_the_amount_from_every_held_seat(
    api, committed_show: CommittedShow
):
    token = await hold_token(api, committed_show, committed_show.seat_ids[:3])

    resp = await post_payment(api, token)

    assert resp.status_code == 201
    data = resp.json()
    assert data["amount_paise"] == 3 * ALL_IN
    assert uuid.UUID(data["payment_id"]) and uuid.UUID(data["gateway_session_id"])
    assert data["hold_expires_at"]
    assert await attempt_statuses(committed_show, data["payment_id"]) == ["pending"]


async def test_an_amount_sent_by_the_client_is_ignored(
    api, committed_show: CommittedShow
):
    token = await hold_token(api, committed_show, committed_show.seat_ids[:1])

    resp = await api.post(
        "/payments",
        json={"hold_token": token, "amount_paise": 1},
        headers={"Idempotency-Key": "k-amount"},
    )

    assert resp.json()["amount_paise"] == ALL_IN


async def test_missing_idempotency_key_is_422(api, committed_show: CommittedShow):
    token = await hold_token(api, committed_show, committed_show.seat_ids[:1])

    resp = await api.post("/payments", json={"hold_token": token})

    assert resp.status_code == 422
    assert await payment_count(committed_show) == 0


async def test_unknown_hold_is_410(api, committed_show: CommittedShow):
    resp = await post_payment(api, "no-such-token")

    assert resp.status_code == 410
    assert resp.json()["error"]["code"] == "hold_expired"


async def test_expired_hold_is_410(committed_show: CommittedShow, redis_client: Redis):
    async with build_api(
        committed_show, redis=redis_client, hold_ttl_seconds=1
    ) as client:
        token = await hold_token(client, committed_show, committed_show.seat_ids[:1])
        await asyncio.sleep(1.2)

        resp = await post_payment(client, token)

    assert resp.status_code == 410
    assert await payment_count(committed_show) == 0


async def test_a_seat_already_booked_is_409_and_creates_nothing(
    api, committed_show: CommittedShow
):
    seats = committed_show.seat_ids[:2]
    token = await hold_token(api, committed_show, seats)
    await book_in_postgres(committed_show, seats[1])

    resp = await post_payment(api, token)

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "seat_already_booked"
    assert resp.json()["error"]["details"] == {"seat_ids": [seats[1]]}
    assert await payment_count(committed_show) == 0


async def test_same_key_and_body_replays_the_same_payment(
    api, committed_show: CommittedShow
):
    first, token, key = await start_payment(
        api, committed_show, committed_show.seat_ids[:2]
    )

    again = await post_payment(api, token, key)

    assert again.status_code == 201
    assert again.json() == first
    assert await payment_count(committed_show) == 1


async def test_replay_still_works_after_the_hold_is_gone(
    api, committed_show: CommittedShow
):
    first, token, key = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )
    await api.delete(f"/holds/{token}")

    again = await post_payment(api, token, key)

    assert again.json() == first


async def test_same_key_with_another_hold_is_422(api, committed_show: CommittedShow):
    _, _, key = await start_payment(api, committed_show, committed_show.seat_ids[:1])
    other = await hold_token(api, committed_show, committed_show.seat_ids[1:2])

    resp = await post_payment(api, other, key)

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "idempotency_key_reused"
    assert await payment_count(committed_show) == 1


async def test_another_key_for_the_same_hold_is_409_with_the_payment_id(
    api, committed_show: CommittedShow
):
    first, token, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )

    resp = await post_payment(api, token, "a-different-key")

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "payment_exists"
    assert resp.json()["error"]["details"] == {"payment_id": first["payment_id"]}


async def test_concurrent_posts_with_one_key_make_one_payment_and_one_attempt(
    api, committed_show: CommittedShow
):
    token = await hold_token(api, committed_show, committed_show.seat_ids[:2])
    await warm_pool(committed_show.engine)

    responses = await run_together(
        [lambda: post_payment(api, token, "same-key") for _ in range(20)]
    )

    assert [r.status_code for r in responses] == [201] * 20
    assert len({r.text for r in responses}) == 1
    assert await payment_count(committed_show) == 1
    payment_id = responses[0].json()["payment_id"]
    assert await attempt_statuses(committed_show, payment_id) == ["pending"]


async def test_concurrent_posts_with_different_keys_make_one_payment(
    api, committed_show: CommittedShow
):
    token = await hold_token(api, committed_show, committed_show.seat_ids[:2])
    await warm_pool(committed_show.engine)

    responses = await run_together(
        [lambda: post_payment(api, token) for _ in range(20)]
    )

    assert sorted(r.status_code for r in responses) == [201] + [409] * 19
    assert await payment_count(committed_show) == 1


async def test_too_many_payment_requests_for_one_user_are_429(
    committed_show: CommittedShow, redis_client: Redis
):
    async with build_api(
        committed_show,
        redis=redis_client,
        rate_limit_enabled=True,
        rate_limit_capacity=2,
        rate_limit_refill_per_second=0.01,
    ) as client:
        token = await hold_token(client, committed_show, committed_show.seat_ids[:1])
        first = await post_payment(client, token, "rl-key")
        second = await post_payment(client, token, "rl-key")
        third = await post_payment(client, token, "rl-key")

    assert [first.status_code, second.status_code] == [201, 201]
    assert third.status_code == 429
    assert third.json()["error"]["code"] == "rate_limited"
    assert int(third.headers["Retry-After"]) >= 1


async def test_get_payment_shows_status_and_attempts(
    api, committed_show: CommittedShow
):
    seats = committed_show.seat_ids[:2]
    started, _, _ = await start_payment(api, committed_show, seats)

    resp = await api.get(f"/payments/{started['payment_id']}")

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "pending"
    assert data["amount_paise"] == 2 * ALL_IN
    assert data["show_id"] == committed_show.show_id
    assert data["seat_ids"] == seats
    assert data["booking_id"] is None
    assert [(a["id"], a["status"], a["finished_at"]) for a in data["attempts"]] == [
        (started["gateway_session_id"], "pending", None)
    ]


async def test_get_unknown_payment_is_404(api):
    resp = await api.get(f"/payments/{uuid.uuid4()}")

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "payment_not_found"


async def test_payments_are_in_the_openapi_document(api):
    spec = (await api.get("/openapi.json")).json()

    post = spec["paths"]["/payments"]["post"]
    assert {"409", "410", "422", "429"} <= set(post["responses"])
    header = next(p for p in post["parameters"] if p["name"] == "idempotency-key")
    assert header["required"] is True
    assert "/payments/{payment_id}" in spec["paths"]


async def test_a_twin_request_committing_between_two_reads_is_still_a_replay(
    api, committed_show: CommittedShow, monkeypatch: pytest.MonkeyPatch
):
    # Forces one interleaving: request A reads "no holds row yet", then request
    # B (same key) runs to completion, then A carries on. It once answered 422.
    token = await hold_token(api, committed_show, committed_show.seat_ids[:1])
    real_find_hold = payments_repo.find_hold
    twin: list[httpx.Response] = []

    async def find_hold_then_let_twin_finish(db, wanted):
        monkeypatch.setattr(payments_repo, "find_hold", real_find_hold)
        stale = await real_find_hold(db, wanted)
        twin.append(await post_payment(api, token, "twin-key"))
        return stale

    monkeypatch.setattr(payments_repo, "find_hold", find_hold_then_let_twin_finish)

    resp = await post_payment(api, token, "twin-key")

    assert [twin[0].status_code, resp.status_code] == [201, 201]
    assert resp.json() == twin[0].json()
    assert await payment_count(committed_show) == 1
