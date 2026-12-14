"""Small helpers shared by the Redis-layer tests."""

import asyncio
import inspect
import itertools
from collections.abc import Awaitable, Callable

import httpx
from sqlalchemy import text

from tests.conftest import CommittedShow

_counter = itertools.count()


def fresh_key() -> str:
    return f"key-{next(_counter)}"


def hold_body(w: CommittedShow, seats: list[int], user: str = "u1") -> dict:
    return {"show_id": w.show_id, "seat_ids": list(seats), "user_id": user}


async def post_hold(
    client: httpx.AsyncClient,
    w: CommittedShow,
    seats: list[int],
    user: str = "u1",
    key: str | None = None,
) -> httpx.Response:
    return await client.post(
        "/holds",
        json=hold_body(w, seats, user),
        headers={"Idempotency-Key": key or fresh_key()},
    )


async def post_booking(
    client: httpx.AsyncClient,
    w: CommittedShow,
    seats: list[int],
    user: str = "u1",
    hold_token: str | None = None,
    key: str | None = None,
) -> httpx.Response:
    body = hold_body(w, seats, user)
    if hold_token is not None:
        body["hold_token"] = hold_token
    return await client.post(
        "/bookings", json=body, headers={"Idempotency-Key": key or fresh_key()}
    )


async def run_together(makers: list[Callable[[], Awaitable]]) -> list:
    """Start every coroutine at the same moment (one shared start signal)."""
    start = asyncio.Event()

    async def go(make: Callable[[], Awaitable]):
        await start.wait()
        return await make()

    tasks = [asyncio.create_task(go(m)) for m in makers]
    await asyncio.sleep(0)  # let every task reach start.wait()
    start.set()
    return await asyncio.wait_for(asyncio.gather(*tasks), 120)


async def eventually(check: Callable, timeout: float = 3.0, interval: float = 0.05):
    """Poll `check` (sync or async) until it is truthy; fail after `timeout`."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        result = check()
        if inspect.isawaitable(result):
            result = await result
        if result:
            return result
        if loop.time() >= deadline:
            raise AssertionError(f"condition not met within {timeout} s")
        await asyncio.sleep(interval)


async def book_in_postgres(w: CommittedShow, seat_id: int, user: str = "pg") -> None:
    async with w.engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO bookings (show_id, seat_id, user_id) "
                "VALUES (:s, :seat, :u)"
            ),
            {"s": w.show_id, "seat": seat_id, "u": user},
        )


async def booking_count(w: CommittedShow) -> int:
    async with w.engine.connect() as c:
        return (
            await c.execute(
                text("SELECT count(*) FROM bookings WHERE show_id = :s"),
                {"s": w.show_id},
            )
        ).scalar_one()
