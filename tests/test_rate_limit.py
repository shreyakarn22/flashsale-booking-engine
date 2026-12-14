"""Slice 6c: the Redis token bucket and the rate_limit dependency."""

from collections import Counter

import httpx
from fastapi import Depends, FastAPI
from redis.asyncio import Redis

from app.api.rate_limit import rate_limit
from app.config import Settings
from app.errors import register_error_handlers
from tests.conftest import CommittedShow, build_api, warm_pool
from tests.hold_utils import eventually, post_booking, post_hold, run_together

LIMITED = {
    "rate_limit_enabled": True,
    "rate_limit_capacity": 3,
    "rate_limit_refill_per_second": 2.0,  # one token every 0.5 s
}


async def join(client: httpx.AsyncClient, w: CommittedShow, user: str):
    return await client.post(f"/shows/{w.show_id}/queue", json={"user_id": user})


async def test_the_request_after_the_limit_is_429_with_retry_after(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client, **LIMITED) as client:
        first = [await post_hold(client, w, [s], "ann") for s in w.seat_ids[:3]]
        fourth = await post_hold(client, w, [w.seat_ids[3]], "ann")

    assert [r.status_code for r in first] == [201, 201, 201]
    assert fourth.status_code == 429
    assert fourth.json()["error"]["code"] == "rate_limited"
    assert fourth.json()["error"]["request_id"]
    assert int(fourth.headers["Retry-After"]) >= 1


async def test_retry_after_matches_the_refill_speed(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    slow = {**LIMITED, "rate_limit_capacity": 1, "rate_limit_refill_per_second": 0.1}
    async with build_api(w, redis=redis_client, **slow) as client:
        await post_hold(client, w, [w.seat_ids[0]], "ann")
        limited = await post_hold(client, w, [w.seat_ids[1]], "ann")

    assert limited.status_code == 429
    assert 9 <= int(limited.headers["Retry-After"]) <= 10  # one token per 10 s


async def test_the_bucket_refills_after_the_window(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client, **LIMITED) as client:
        for s in w.seat_ids[:3]:
            await post_hold(client, w, [s], "ann")
        assert (await post_hold(client, w, [w.seat_ids[3]], "ann")).status_code == 429

        async def allowed_again() -> bool:
            resp = await post_hold(client, w, [w.seat_ids[3]], "ann")
            return resp.status_code == 201

        await eventually(allowed_again, timeout=3.0, interval=0.1)


async def test_two_users_have_separate_buckets(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client, **LIMITED) as client:
        for s in w.seat_ids[:3]:
            await post_hold(client, w, [s], "ann")
        ann = await post_hold(client, w, [w.seat_ids[3]], "ann")
        bob = await post_hold(client, w, [w.seat_ids[4]], "bob")

    assert ann.status_code == 429
    assert bob.status_code == 201


async def test_each_endpoint_has_its_own_bucket(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client, **LIMITED) as client:
        for s in w.seat_ids[:3]:
            await post_hold(client, w, [s], "ann")
        assert (await post_hold(client, w, [w.seat_ids[3]], "ann")).status_code == 429

        joined = await join(client, w, "ann")

    assert joined.status_code == 200


async def test_post_bookings_is_limited(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client, **LIMITED) as client:
        codes = [
            (await post_booking(client, w, [s], "ann")).status_code
            for s in w.seat_ids[:4]
        ]

    assert codes == [201, 201, 201, 429]


async def test_joining_the_queue_is_limited(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client, **LIMITED) as client:
        codes = [(await join(client, w, "ann")).status_code for _ in range(4)]

    assert codes == [200, 200, 200, 429]


async def test_the_limit_holds_under_concurrency(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await warm_pool(w.engine, 30)
    async with build_api(w, redis=redis_client, **LIMITED) as client:
        responses = await run_together([lambda: join(client, w, "ann")] * 20)

    assert Counter(r.status_code for r in responses) == {200: 3, 429: 17}


async def test_a_body_without_a_user_id_is_a_422_not_a_429_or_500(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with build_api(w, redis=redis_client, **LIMITED) as client:
        resp = await client.post(
            "/holds", json={"show_id": w.show_id}, headers={"Idempotency-Key": "k"}
        )

    assert resp.status_code == 422


# --- the dependency on its own: it must never take sales down ---------------


def tiny_app(redis: Redis | None) -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)
    app.state.settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@127.0.0.1:5432/x",
        redis_url="redis://127.0.0.1:6379/0",
        **LIMITED,
    )
    if redis is not None:
        app.state.redis = redis

    @app.post("/x", dependencies=[Depends(rate_limit("x"))])
    async def x(payload: dict):
        return {"ok": True}

    return app


async def test_when_redis_is_down_the_limiter_lets_requests_through():
    dead = Redis.from_url("redis://127.0.0.1:1/0")
    transport = httpx.ASGITransport(app=tiny_app(dead))
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            codes = [
                (await c.post("/x", json={"user_id": "ann"})).status_code
                for _ in range(5)  # more than the capacity of 3
            ]
    finally:
        await dead.aclose()

    assert codes == [200] * 5  # nothing is counted, nothing is blocked


async def test_when_the_limiter_works_the_tiny_app_limits(redis_client: Redis):
    transport = httpx.ASGITransport(app=tiny_app(redis_client))
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        codes = [
            (await c.post("/x", json={"user_id": "ann"})).status_code for _ in range(4)
        ]

    assert codes == [200, 200, 200, 429]
