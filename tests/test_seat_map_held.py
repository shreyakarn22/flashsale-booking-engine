"""The seat map marks held seats from Redis, in one round trip."""

import httpx
from redis.asyncio import Redis

from app.repositories.holds import seat_key
from tests.conftest import CommittedShow, build_api
from tests.hold_utils import book_in_postgres, post_hold


def by_id(body: dict) -> dict[int, str]:
    return {s["id"]: s["status"] for s in body["seats"]}


async def test_held_seats_show_as_held(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    await post_hold(api, w, w.seat_ids[:2], "alice")

    body = (await api.get(f"/shows/{w.show_id}/seats")).json()

    assert body["holds_known"] is True
    status = by_id(body)
    assert [status[s] for s in w.seat_ids[:3]] == ["held", "held", "available"]


async def test_booked_wins_over_held(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await book_in_postgres(w, w.seat_ids[0])
    await redis_client.set(seat_key(w.show_id, w.seat_ids[0]), "stale-token")

    status = by_id((await api.get(f"/shows/{w.show_id}/seats")).json())

    assert status[w.seat_ids[0]] == "booked"


async def test_the_seat_map_asks_redis_once(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    calls: list[str] = []
    real = redis_client.execute_command

    async def spy(*args, **kwargs):
        calls.append(str(args[0]))
        return await real(*args, **kwargs)

    redis_client.execute_command = spy  # type: ignore[method-assign]
    try:
        resp = await api.get(f"/shows/{w.show_id}/seats")
    finally:
        redis_client.execute_command = real  # type: ignore[method-assign]

    assert resp.status_code == 200
    assert calls == ["MGET"]


async def test_when_redis_fails_holds_are_unknown_and_seats_show_available(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client) as client:
        await post_hold(client, w, [w.seat_ids[0]], "alice")
    dead = Redis.from_url("redis://127.0.0.1:1/0")
    try:
        async with build_api(w, redis=dead) as client:
            resp = await client.get(f"/shows/{w.show_id}/seats")
    finally:
        await dead.aclose()

    assert resp.status_code == 200
    body = resp.json()
    assert body["holds_known"] is False
    assert set(by_id(body).values()) == {"available"}
