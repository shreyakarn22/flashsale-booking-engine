"""GET /shows/{id}/seats/stream: a snapshot, then deltas, with heartbeats."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
import uvicorn
from redis.asyncio import Redis

from app.api.stream import seat_stream
from app.config import Settings
from app.main import create_app
from app.services import seat_events
from tests.conftest import CommittedShow
from tests.hold_utils import eventually, post_hold

SHOW = 9


def parse(chunk: str) -> tuple[str, dict]:
    name, data = chunk.strip().split("\n")
    return name.removeprefix("event: "), json.loads(data.removeprefix("data: "))


async def next_chunk(stream) -> str:
    return await asyncio.wait_for(anext(stream), 5)


async def snapshot() -> str:
    return '{"seats": []}'


@pytest.fixture
async def open_stream(redis_client: Redis) -> AsyncIterator:
    streams = []

    def make(load=snapshot, heartbeat: float = 30.0, redis: Redis = redis_client):
        streams.append(seat_stream(redis, SHOW, load, heartbeat))
        return streams[-1]

    yield make
    for stream in streams:
        await stream.aclose()


async def test_snapshot_first_then_deltas(open_stream, redis_client):
    stream = open_stream()
    assert parse(await next_chunk(stream)) == ("snapshot", {"seats": []})

    await seat_events.publish(redis_client, SHOW, "held", [1, 2])
    await seat_events.publish(redis_client, SHOW + 1, "held", [3])  # other show
    await seat_events.publish(redis_client, SHOW, "booked", [1])

    assert parse(await next_chunk(stream)) == (
        "seats",
        {"type": "seats", "show_id": SHOW, "status": "held", "seat_ids": [1, 2]},
    )
    assert parse(await next_chunk(stream))[1]["status"] == "booked"


async def test_a_change_during_the_snapshot_is_not_lost(open_stream, redis_client):
    async def slow_snapshot() -> str:
        # The seat changes after the snapshot was read, before it was sent.
        await seat_events.publish(redis_client, SHOW, "held", [5])
        return '{"seats": []}'

    stream = open_stream(load=slow_snapshot)
    await next_chunk(stream)

    assert parse(await next_chunk(stream))[1]["seat_ids"] == [5]


async def test_a_quiet_stream_sends_heartbeats(open_stream):
    stream = open_stream(heartbeat=0.1)
    await next_chunk(stream)

    assert [await next_chunk(stream) for _ in range(2)] == [": ping\n\n"] * 2


async def test_a_heartbeat_longer_than_the_socket_timeout_is_fine(
    open_stream, redis_server_url
):
    redis = Redis.from_url(redis_server_url, socket_timeout=0.2)
    stream = open_stream(heartbeat=0.6, redis=redis)
    await next_chunk(stream)

    assert await next_chunk(stream) == ": ping\n\n"
    await stream.aclose()
    await redis.aclose()


async def test_the_stream_ends_when_the_redis_connection_drops(
    open_stream, redis_client
):
    stream = open_stream(heartbeat=0.1)
    await next_chunk(stream)

    await redis_client.execute_command("CLIENT", "KILL", "TYPE", "pubsub")

    # redis-py may reconnect by itself, but messages were missed meanwhile, so
    # the client must reconnect and take a new snapshot.
    async def drain() -> None:
        async for _ in stream:
            pass

    await asyncio.wait_for(drain(), 5)


async def test_closing_the_stream_unsubscribes(open_stream, redis_client):
    stream = open_stream()
    await next_chunk(stream)
    channel = seat_events.channel(SHOW)

    await stream.aclose()

    async def nobody() -> bool:
        [(_, count)] = await redis_client.pubsub_numsub(channel)
        return count == 0

    await eventually(nobody)


# --- over real HTTP ----------------------------------------------------------


@asynccontextmanager
async def serve(settings: Settings) -> AsyncIterator[str]:
    """One API instance on a real port, lifespan and all."""
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings),
            port=0,
            log_config=None,
            timeout_graceful_shutdown=1,
        )
    )
    task = asyncio.create_task(server.serve())
    try:
        await eventually(lambda: server.started, timeout=10)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, 10)


@pytest.fixture
def live_settings(migrated_pg_url, redis_server_url, redis_client) -> Settings:
    return Settings(
        _env_file=None,
        database_url=migrated_pg_url,
        redis_url=redis_server_url,
        rate_limit_enabled=False,
        sse_heartbeat_seconds=0.2,
    )


async def read_event(lines) -> tuple[str, dict]:
    """The next event, skipping heartbeats."""
    async with asyncio.timeout(5):
        name = None
        async for line in lines:
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                return name, json.loads(line.removeprefix("data: "))
    raise AssertionError("the stream ended")


async def test_a_hold_on_one_instance_reaches_a_stream_on_another(
    committed_show: CommittedShow, live_settings
):
    w = committed_show
    seats = w.seat_ids[:2]
    async with serve(live_settings) as first, serve(live_settings) as second:
        async with httpx.AsyncClient(timeout=10) as http:
            url = f"{first}/shows/{w.show_id}/seats/stream"
            async with http.stream("GET", url) as response:
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/event-stream")
                assert response.headers["cache-control"] == "no-cache"
                lines = response.aiter_lines()
                name, data = await read_event(lines)
                assert name == "snapshot"
                assert (
                    data == (await http.get(f"{first}/shows/{w.show_id}/seats")).json()
                )

                async with httpx.AsyncClient(base_url=second) as other:
                    assert (await post_hold(other, w, seats)).status_code == 201

                assert await read_event(lines) == (
                    "seats",
                    {
                        "type": "seats",
                        "show_id": w.show_id,
                        "status": "held",
                        "seat_ids": seats,
                    },
                )


async def test_streaming_an_unknown_show_is_404(committed_show, live_settings):
    async with serve(live_settings) as url, httpx.AsyncClient() as http:
        response = await http.get(f"{url}/shows/999999/seats/stream")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "show_not_found"


async def test_streaming_while_redis_is_down_is_503(committed_show, live_settings):
    down = live_settings.model_copy(update={"redis_url": "redis://127.0.0.1:1/0"})
    async with serve(down) as url, httpx.AsyncClient(timeout=30) as http:
        response = await http.get(f"{url}/shows/{committed_show.show_id}/seats/stream")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "redis_unavailable"
