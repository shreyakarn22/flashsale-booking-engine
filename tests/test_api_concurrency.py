"""100 requests at once through the real ASGI app, both locking strategies."""

import asyncio
from collections import Counter

import httpx
import pytest
from sqlalchemy import text

from tests.conftest import CommittedShow, build_api, warm_pool

TIMEOUT_SECONDS = 120  # a deadlock must fail the test, not hang it


async def fire_together(
    client: httpx.AsyncClient, requests: list[tuple[dict, str]]
) -> list[httpx.Response]:
    """Send every request at the same moment (one shared start signal)."""
    start = asyncio.Event()

    async def send(payload: dict, idem_key: str) -> httpx.Response:
        await start.wait()
        return await client.post(
            "/bookings", json=payload, headers={"Idempotency-Key": idem_key}
        )

    tasks = [asyncio.create_task(send(p, k)) for p, k in requests]
    await asyncio.sleep(0)  # let every task reach start.wait()
    start.set()
    return await asyncio.wait_for(asyncio.gather(*tasks), TIMEOUT_SECONDS)


@pytest.mark.parametrize("strategy", ["pessimistic", "optimistic"])
async def test_100_posts_for_one_seat_give_one_201_and_99_409(
    committed_show: CommittedShow, strategy: str, redis_client
):
    w = committed_show
    # Warm pool: without it the connections open one by one and the requests
    # barely overlap, which hides races.
    await warm_pool(w.engine, 40)
    requests = [
        (
            {"show_id": w.show_id, "seat_ids": [w.seat_ids[0]], "user_id": f"user-{i}"},
            f"key-{i}",
        )
        for i in range(100)
    ]

    async with build_api(w, strategy, redis=redis_client) as client:
        responses = await fire_together(client, requests)

    assert Counter(r.status_code for r in responses) == {201: 1, 409: 99}
    async with w.engine.connect() as c:
        rows = (
            await c.execute(
                text("SELECT seat_id FROM bookings WHERE show_id = :s"),
                {"s": w.show_id},
            )
        ).all()
    assert [r.seat_id for r in rows] == [w.seat_ids[0]]
    # Only the winner's key is stored: the 99 failures rolled theirs back.
    async with w.engine.connect() as c:
        stored = (
            await c.execute(
                text(
                    "SELECT count(*) FROM idempotency_keys WHERE user_id LIKE 'user-%'"
                )
            )
        ).scalar_one()
    assert stored == 1


@pytest.mark.parametrize("strategy", ["pessimistic", "optimistic"])
async def test_one_key_sent_100_times_at_once_gives_one_booking(
    committed_show: CommittedShow, strategy: str, redis_client
):
    w = committed_show
    await warm_pool(w.engine, 40)
    payload = {"show_id": w.show_id, "seat_ids": w.seat_ids[:3], "user_id": "same-user"}

    async with build_api(w, strategy, redis=redis_client) as client:
        responses = await fire_together(client, [(payload, "one-key")] * 100)

    assert {r.status_code for r in responses} == {201}
    assert len({r.content for r in responses}) == 1
    async with w.engine.connect() as c:
        count = (
            await c.execute(
                text("SELECT count(*) FROM bookings WHERE show_id = :s"),
                {"s": w.show_id},
            )
        ).scalar_one()
    assert count == 3
