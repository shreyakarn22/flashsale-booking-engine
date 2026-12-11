"""Many users booking at the same moment, on real Postgres, both strategies."""

import asyncio
import random
from collections import Counter

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import SeatAlreadyBooked
from app.services.booking import book_seats
from tests.conftest import CommittedShow

STRATEGIES = ["pessimistic", "optimistic"]
TIMEOUT_SECONDS = 120  # a deadlock must fail the test, not hang it


async def attempt(
    world: CommittedShow,
    start: asyncio.Event,
    user_id: str,
    seat_ids: list[int],
    strategy: str,
) -> str:
    # Wait BEFORE taking a pool connection: 100 tasks share 40 connections, and
    # a task that waits here must not be holding one.
    await start.wait()
    async with AsyncSession(world.engine) as session:
        try:
            await book_seats(
                session,
                show_id=world.show_id,
                seat_ids=seat_ids,
                user_id=user_id,
                strategy=strategy,
            )
            await session.commit()
        except SeatAlreadyBooked:
            await session.rollback()
            return "conflict"
    return "booked"


async def run_together(
    world: CommittedShow, requests: list[tuple[str, list[int]]], strategy: str
) -> list[str | BaseException]:
    """Start every request at once; exceptions come back as values."""
    start = asyncio.Event()
    tasks = [
        asyncio.create_task(attempt(world, start, user, seats, strategy))
        for user, seats in requests
    ]
    await asyncio.sleep(0)  # let every task reach start.wait()
    start.set()
    return await asyncio.wait_for(
        asyncio.gather(*tasks, return_exceptions=True), TIMEOUT_SECONDS
    )


async def all_bookings(world: CommittedShow) -> list[tuple[int, str]]:
    async with AsyncSession(world.engine) as s:
        rows = await s.execute(
            text("SELECT seat_id, user_id FROM bookings WHERE show_id = :s"),
            {"s": world.show_id},
        )
        return [(seat_id, user_id) for seat_id, user_id in rows]


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_100_users_one_seat_exactly_one_wins(
    committed_show: CommittedShow, strategy
):
    w = committed_show
    seat = w.seat_ids[0]
    requests = [(f"user-{i}", [seat]) for i in range(100)]

    results = await run_together(w, requests, strategy)

    assert Counter(results) == {"booked": 1, "conflict": 99}
    rows = await all_bookings(w)
    assert len(rows) == 1
    assert rows[0][0] == seat


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_30_users_random_3_seat_sets_no_double_booking_no_partials(
    committed_show: CommittedShow, strategy, seed
):
    w = committed_show
    rng = random.Random(seed)
    # random.sample returns the seats in random order, so requests overlap and
    # arrive with different orderings. The service sorts them before locking.
    requests = [(f"user-{i}", rng.sample(w.seat_ids, 3)) for i in range(30)]

    results = await run_together(w, requests, strategy)

    # Only "booked" or "conflict": no deadlock error, no other exception.
    errors = [r for r in results if isinstance(r, BaseException)]
    assert errors == []
    successes = [
        user for (user, _), r in zip(requests, results, strict=True) if r == "booked"
    ]
    assert len(successes) >= 1

    rows = await all_bookings(w)
    seat_counts = Counter(seat_id for seat_id, _ in rows)
    assert max(seat_counts.values()) == 1  # no seat booked twice
    assert len(rows) == 3 * len(successes)  # no partial bookings
    per_user = Counter(user for _, user in rows)
    assert set(per_user) == set(successes)
    assert set(per_user.values()) == {3}
    # Each successful user got exactly the seats they asked for.
    asked = dict(requests)
    for user in successes:
        got = {seat_id for seat_id, u in rows if u == user}
        assert got == set(asked[user])
