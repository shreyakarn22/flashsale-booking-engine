"""Slice 6b: the waiting room (Redis sorted set, FIFO) and its admitter."""

import asyncio
from datetime import datetime

import httpx
from redis.asyncio import Redis

from app.services import waiting_room
from app.workers import admitter
from tests.conftest import CommittedShow, build_api
from tests.hold_utils import eventually, post_hold


async def join(api: httpx.AsyncClient, w: CommittedShow, user: str) -> httpx.Response:
    return await api.post(f"/shows/{w.show_id}/queue", json={"user_id": user})


async def status(api: httpx.AsyncClient, w: CommittedShow, user: str) -> httpx.Response:
    return await api.get(f"/shows/{w.show_id}/queue/{user}")


def waiting_at(position: int) -> dict:
    return {"status": "waiting", "position": position, "admitted_until": None}


# --- joining and position ---------------------------------------------------


async def test_joining_gives_fifo_positions(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    for i, user in enumerate(["ann", "bob", "cat", "dan"], start=1):
        resp = await join(api, w, user)
        assert resp.status_code == 200
        assert resp.json() == waiting_at(i)

    assert (await status(api, w, "cat")).json() == waiting_at(3)


async def test_joining_twice_is_harmless(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await join(api, w, "ann")
    await join(api, w, "bob")

    again = await join(api, w, "ann")

    assert again.json() == waiting_at(1)  # still first
    assert await redis_client.zcard(f"queue:{w.show_id}") == 2


async def test_joining_an_unknown_show_is_404(api: httpx.AsyncClient):
    resp = await api.post("/shows/999999999/queue", json={"user_id": "ann"})

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "show_not_found"


async def test_a_user_who_never_joined_is_404(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    resp = await status(api, committed_show, "ghost")

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_in_queue"


# --- admitting --------------------------------------------------------------


async def test_admit_next_admits_exactly_n_in_order_and_positions_update(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    users = [f"u{i}" for i in range(10)]
    for u in users:
        await join(api, w, u)

    admitted = await waiting_room.admit_next(redis_client, w.show_id, 3, 60_000)

    assert admitted == users[:3]
    for u in users[:3]:
        body = (await status(api, w, u)).json()
        assert (body["status"], body["position"]) == ("admitted", None)
    assert (await status(api, w, "u3")).json() == waiting_at(1)
    assert (await status(api, w, "u9")).json() == waiting_at(7)
    assert await redis_client.zcard(f"queue:{w.show_id}") == 7


async def test_admit_next_with_a_short_queue_admits_who_is_there(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await join(api, w, "ann")

    assert await waiting_room.admit_next(redis_client, w.show_id, 5, 60_000) == ["ann"]
    assert await waiting_room.admit_next(redis_client, w.show_id, 5, 60_000) == []


async def test_an_admitted_user_who_joins_again_is_not_requeued(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await join(api, w, "ann")
    await waiting_room.admit_next(redis_client, w.show_id, 1, 60_000)

    again = await join(api, w, "ann")

    body = again.json()
    assert (body["status"], body["position"]) == ("admitted", None)
    assert await redis_client.zcard(f"queue:{w.show_id}") == 0


async def test_admission_expires(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await join(api, w, "ann")
    await waiting_room.admit_next(redis_client, w.show_id, 1, 300)

    await eventually(lambda: _not_in_queue(api, w, "ann"))


async def _not_in_queue(api, w, user) -> bool:
    return (await status(api, w, user)).status_code == 404


# --- the waiting room in front of POST /holds -------------------------------


async def test_holds_need_admission_only_when_required(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    s = w.seat_ids
    async with build_api(w, redis=redis_client, waiting_room_required=True) as client:
        blocked = await post_hold(client, w, [s[0]], "ann")
        await join(client, w, "ann")
        still_waiting = await post_hold(client, w, [s[0]], "ann")
        await waiting_room.admit_next(redis_client, w.show_id, 1, 60_000)
        allowed = await post_hold(client, w, [s[0]], "ann")

    assert blocked.status_code == still_waiting.status_code == 403
    assert blocked.json()["error"]["code"] == "not_admitted"
    assert allowed.status_code == 201


async def test_holds_do_not_need_admission_by_default(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show

    assert (await post_hold(api, w, [w.seat_ids[0]], "ann")).status_code == 201


# --- the admitter -----------------------------------------------------------


async def test_two_ticks_at_once_admit_n_not_2n(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    for i in range(10):
        await join(api, w, f"u{i}")

    first, second = await asyncio.gather(
        admitter.tick(redis_client, per_second=3, admit_ttl_seconds=60),
        admitter.tick(redis_client, per_second=3, admit_ttl_seconds=60),
    )

    assert sorted([first is None, second is None]) == [False, True]  # one got the lock
    assert await redis_client.zcard(f"queue:{w.show_id}") == 7  # 3 admitted, not 6


async def test_the_next_tick_works_once_the_lock_has_expired(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    for i in range(10):
        await join(api, w, f"u{i}")
    await admitter.tick(redis_client, per_second=3, admit_ttl_seconds=60, lock_ms=200)
    assert (
        await admitter.tick(
            redis_client, per_second=3, admit_ttl_seconds=60, lock_ms=200
        )
        is None
    )

    async def ticked() -> bool:
        return await admitter.tick(
            redis_client, per_second=3, admit_ttl_seconds=60, lock_ms=200
        ) == {w.show_id: ["u3", "u4", "u5"]}

    await eventually(ticked)


async def test_an_admitted_user_is_told_until_when(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    waiting = (await join(api, w, "ann")).json()
    assert waiting["admitted_until"] is None

    await admitter.tick(redis_client, per_second=1, admit_ttl_seconds=60)

    body = (await status(api, w, "ann")).json()
    expires_ms = await redis_client.pexpiretime(f"admitted:{w.show_id}:ann")
    until = datetime.fromisoformat(body["admitted_until"])
    assert abs(until.timestamp() * 1000 - expires_ms) <= 1
    assert (await join(api, w, "ann")).json() == body  # joining again agrees
