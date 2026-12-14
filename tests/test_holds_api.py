"""Slice 6: POST /holds and DELETE /holds/{token}, on real Postgres and Redis."""

import random
from collections import Counter
from datetime import UTC, datetime

import httpx
from redis.asyncio import Redis

from app.repositories.holds import seat_key, token_key, user_key
from tests.conftest import CommittedShow, build_api, warm_pool
from tests.hold_utils import (
    book_in_postgres,
    eventually,
    fresh_key,
    hold_body,
    post_hold,
    run_together,
)


async def seat_keys(redis: Redis, w: CommittedShow) -> dict[str, str]:
    """Every seat key of the show with its token, read straight from Redis."""
    found = {}
    async for k in redis.scan_iter(match=f"hold:{w.show_id}:seat:*"):
        found[k.decode()] = (await redis.get(k)).decode()
    return found


async def seat_statuses(api: httpx.AsyncClient, w: CommittedShow) -> dict[int, str]:
    body = (await api.get(f"/shows/{w.show_id}/seats")).json()
    return {s["id"]: s["status"] for s in body["seats"]}


# --- POST /holds: the happy path and validation -----------------------------


async def test_hold_returns_201_with_token_expiry_and_seats(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    resp = await post_hold(api, w, [w.seat_ids[2], w.seat_ids[0]])

    assert resp.status_code == 201
    body = resp.json()
    assert set(body) == {"token", "expires_at", "seat_ids"}
    assert body["seat_ids"] == sorted([w.seat_ids[0], w.seat_ids[2]])
    expires = datetime.fromisoformat(body["expires_at"])
    assert expires.tzinfo is not None
    assert 280 < (expires - datetime.now(UTC)).total_seconds() <= 300
    for seat in body["seat_ids"]:
        assert (await redis_client.get(seat_key(w.show_id, seat))).decode() == (
            body["token"]
        )


async def test_bad_bodies_are_422(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    headers = {"Idempotency-Key": fresh_key()}
    for seats in ([], list(range(1, 8)), [w.seat_ids[0], w.seat_ids[0]]):
        resp = await api.post("/holds", json=hold_body(w, seats), headers=headers)
        assert resp.status_code == 422
    no_key = await api.post("/holds", json=hold_body(w, [w.seat_ids[0]]))
    assert no_key.status_code == 422


async def test_unknown_seat_and_seat_of_another_show_are_404(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    for bad in (999_999_999, w.other_show_seat_id):
        resp = await post_hold(api, w, [w.seat_ids[0], bad])
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "seat_not_found"
        assert resp.json()["error"]["details"] == {"seat_ids": [bad]}
    assert await seat_keys(redis_client, w) == {}


async def test_a_seat_booked_in_postgres_is_refused(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await book_in_postgres(w, w.seat_ids[1])

    resp = await post_hold(api, w, [w.seat_ids[0], w.seat_ids[1]])

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "seat_already_booked"
    assert resp.json()["error"]["details"] == {"seat_ids": [w.seat_ids[1]]}
    assert await seat_keys(redis_client, w) == {}


# --- all or nothing ---------------------------------------------------------


async def test_a_conflict_holds_nothing(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    s = w.seat_ids
    assert (await post_hold(api, w, [s[1]], "alice")).status_code == 201

    resp = await post_hold(api, w, [s[0], s[1], s[2]], "bob")

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "seat_held"
    assert resp.json()["error"]["details"] == {"seat_ids": [s[1]]}
    assert list((await seat_keys(redis_client, w)).keys()) == [
        seat_key(w.show_id, s[1])
    ]
    assert await redis_client.exists(user_key(w.show_id, "bob")) == 0


async def test_100_concurrent_holds_for_one_seat_give_one_201_and_99_409(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await warm_pool(w.engine, 40)
    async with build_api(w, redis=redis_client) as client:
        responses = await run_together(
            [
                lambda i=i: post_hold(client, w, [w.seat_ids[0]], f"user-{i}")
                for i in range(100)
            ]
        )

    assert Counter(r.status_code for r in responses) == {201: 1, 409: 99}
    winner = next(r for r in responses if r.status_code == 201).json()["token"]
    assert await seat_keys(redis_client, w) == {
        seat_key(w.show_id, w.seat_ids[0]): winner
    }


async def test_30_users_with_overlapping_sets_never_share_or_split_a_hold(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    rng = random.Random(1234)
    pool = w.seat_ids[:8]  # 8 seats, 30 users wanting 3 each: heavy overlap
    wanted = {f"user-{i}": rng.sample(pool, 3) for i in range(30)}
    await warm_pool(w.engine, 30)
    async with build_api(w, redis=redis_client) as client:
        responses = await run_together(
            [lambda u=u, s=s: post_hold(client, w, s, u) for u, s in wanted.items()]
        )

    won = [
        (r.json()["token"], sorted(wanted[u]))
        for u, r in zip(wanted, responses, strict=True)
        if r.status_code == 201
    ]
    assert 1 <= len(won) <= 2  # at most 2 disjoint triples fit in 8 seats
    assert all(r.status_code in (201, 409) for r in responses)

    # Checked from Redis itself: every seat key belongs to exactly one winner,
    # each winner owns all 3 of its seats, and no key is left over.
    keys = await seat_keys(redis_client, w)
    assert len(keys) == 3 * len(won)
    for token, seats in won:
        assert [keys[seat_key(w.show_id, s)] for s in seats] == [token] * 3
        stored = await redis_client.hget(token_key(token), "seats")
        assert stored.decode() == ",".join(map(str, seats))


# --- per-user limit ---------------------------------------------------------


async def test_the_same_user_firing_20_one_seat_holds_gets_at_most_6(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await warm_pool(w.engine, 30)
    async with build_api(w, redis=redis_client) as client:
        responses = await run_together(
            [lambda s=s: post_hold(client, w, [s], "greedy") for s in w.seat_ids]
        )

    assert Counter(r.status_code for r in responses) == {201: 6, 409: 14}
    assert {r.json()["error"]["code"] for r in responses if r.status_code == 409} == {
        "hold_limit_exceeded"
    }
    assert len(await seat_keys(redis_client, w)) == 6
    assert await redis_client.zcard(user_key(w.show_id, "greedy")) == 6


async def test_the_limit_is_per_user_and_per_show(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    assert (await post_hold(api, w, w.seat_ids[:4], "alice")).status_code == 201

    over = await post_hold(api, w, w.seat_ids[4:7], "alice")
    assert over.status_code == 409
    assert over.json()["error"]["code"] == "hold_limit_exceeded"

    assert (await post_hold(api, w, w.seat_ids[4:6], "alice")).status_code == 201
    assert (await post_hold(api, w, [w.seat_ids[6]], "bob")).status_code == 201


async def test_user_zset_has_a_ttl_equal_to_the_hold_expiry(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    body = (await post_hold(api, w, w.seat_ids[:2], "alice")).json()
    token = body["token"]

    ukey = user_key(w.show_id, "alice")
    ttl_ms = await redis_client.pttl(ukey)
    assert 0 < ttl_ms <= 300_000
    # One expiry, computed once inside the script, is used everywhere.
    expiry = await redis_client.pexpiretime(ukey)
    scores = [s for _, s in await redis_client.zrange(ukey, 0, -1, withscores=True)]
    assert {int(s) for s in scores} == {expiry}
    assert await redis_client.pexpiretime(token_key(token)) == expiry
    for seat in w.seat_ids[:2]:
        assert await redis_client.pexpiretime(seat_key(w.show_id, seat)) == expiry


# --- expiry -----------------------------------------------------------------


async def test_a_hold_expires_and_the_seat_map_follows(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    seat = w.seat_ids[0]
    async with build_api(w, redis=redis_client, hold_ttl_seconds=1.0) as client:
        assert (await post_hold(client, w, [seat], "alice")).status_code == 201
        assert (await seat_statuses(client, w))[seat] == "held"

        await eventually(lambda: _gone(redis_client, seat_key(w.show_id, seat)))
        assert (await seat_statuses(client, w))[seat] == "available"
        # The seat can be held again, and the old user's count is not stuck.
        assert (await post_hold(client, w, [seat], "bob")).status_code == 201
        assert await redis_client.exists(user_key(w.show_id, "alice")) == 0


async def _gone(redis: Redis, key: str) -> bool:
    return await redis.exists(key) == 0


# --- release ----------------------------------------------------------------


async def test_the_owner_releases_and_releasing_twice_is_fine(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    token = (await post_hold(api, w, w.seat_ids[:2], "alice")).json()["token"]

    first = await api.delete(f"/holds/{token}")
    second = await api.delete(f"/holds/{token}")

    assert first.status_code == 204
    assert second.status_code == 204
    assert await seat_keys(redis_client, w) == {}
    assert await redis_client.exists(token_key(token)) == 0
    assert await redis_client.exists(user_key(w.show_id, "alice")) == 0
    assert (await post_hold(api, w, w.seat_ids[:2], "bob")).status_code == 201


async def test_a_wrong_or_unknown_token_releases_nothing(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    alice = (await post_hold(api, w, [w.seat_ids[0]], "alice")).json()["token"]
    bob = (await post_hold(api, w, [w.seat_ids[1]], "bob")).json()["token"]

    assert (await api.delete("/holds/not-a-real-token")).status_code == 204
    assert (await api.delete(f"/holds/{bob}")).status_code == 204  # bob's own

    keys = await seat_keys(redis_client, w)
    assert keys == {seat_key(w.show_id, w.seat_ids[0]): alice}


async def test_release_never_deletes_a_seat_owned_by_another_token(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    token = (await post_hold(api, w, w.seat_ids[:2], "alice")).json()["token"]
    # Craft the race: the first seat now belongs to somebody else's token.
    stolen = seat_key(w.show_id, w.seat_ids[0])
    await redis_client.set(stolen, "someone-elses-token")

    assert (await api.delete(f"/holds/{token}")).status_code == 204

    assert (await redis_client.get(stolen)).decode() == "someone-elses-token"
    assert await redis_client.exists(seat_key(w.show_id, w.seat_ids[1])) == 0
    assert await redis_client.exists(token_key(token)) == 0


# --- idempotency ------------------------------------------------------------


async def test_the_same_key_and_body_replays_the_same_hold(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    first = await post_hold(api, w, w.seat_ids[:2], "alice", key="k1")
    again = await post_hold(api, w, w.seat_ids[:2], "alice", key="k1")

    assert first.status_code == again.status_code == 201
    assert first.json() == again.json()
    assert len(await seat_keys(redis_client, w)) == 2


async def test_the_same_key_with_other_seats_is_422(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    await post_hold(api, w, [w.seat_ids[0]], "alice", key="k1")

    resp = await post_hold(api, w, [w.seat_ids[1]], "alice", key="k1")

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "idempotency_key_reused"


async def test_one_key_sent_20_times_at_once_gives_one_hold(
    committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    await warm_pool(w.engine, 20)
    async with build_api(w, redis=redis_client) as client:
        responses = await run_together(
            [lambda: post_hold(client, w, w.seat_ids[:2], "alice", key="same")] * 20
        )

    assert {r.status_code for r in responses} == {201}
    assert len({r.json()["token"] for r in responses}) == 1
    assert len(await seat_keys(redis_client, w)) == 2


# --- Redis down -------------------------------------------------------------


async def test_redis_down_gives_503(committed_show: CommittedShow):
    dead = Redis.from_url("redis://127.0.0.1:1/0")  # nothing listens on port 1
    try:
        async with build_api(committed_show, redis=dead) as client:
            resp = await post_hold(client, committed_show, [committed_show.seat_ids[0]])
    finally:
        await dead.aclose()

    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "redis_unavailable"
