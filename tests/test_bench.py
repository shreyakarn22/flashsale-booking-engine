"""`python -m app.bench`: reset the load-test show, then judge a run."""

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app import bench
from app.config import Settings
from app.repositories import bench as bench_repo
from app.repositories.holds import seat_key, user_key
from tests.conftest import CommittedShow, build_api, warm_pool


@pytest.fixture
async def engine(migrated_pg_url: str) -> AsyncIterator[AsyncEngine]:
    """A committing engine; the benchmark show is removed afterwards."""
    engine = create_async_engine(migrated_pg_url, pool_size=40, max_overflow=0)
    try:
        yield engine
    finally:
        async with engine.begin() as c:
            show_id = await bench_repo.find_show(c)
            if show_id is not None:
                await bench_repo.clear_show(c, show_id)
                await c.execute(
                    text("DELETE FROM seats WHERE show_id = :s"), _s(show_id)
                )
                await c.execute(text("DELETE FROM shows WHERE id = :s"), _s(show_id))
                await c.execute(
                    text("DELETE FROM venues WHERE name = :n"),
                    {"n": bench_repo.VENUE_NAME},
                )
        await engine.dispose()


def _s(show_id: int) -> dict:
    return {"s": show_id}


async def _scalar(engine: AsyncEngine, sql: str, **params):
    async with engine.connect() as c:
        return (await c.execute(text(sql), params)).scalar_one()


async def _execute(engine: AsyncEngine, sql: str, **params) -> None:
    async with engine.begin() as c:
        await c.execute(text(sql), params)


async def _seat_ids(engine: AsyncEngine, show_id: int) -> list[int]:
    async with engine.connect() as c:
        rows = await c.execute(
            text("SELECT id FROM seats WHERE show_id = :s ORDER BY id"), _s(show_id)
        )
        return list(rows.scalars())


async def _book(engine: AsyncEngine, show_id: int, seat_id: int, user: str) -> None:
    await _execute(
        engine,
        "INSERT INTO bookings (show_id, seat_id, user_id) VALUES (:s, :seat, :u)",
        s=show_id,
        seat=seat_id,
        u=user,
    )


def _summary(seats: int, users_per_seat: int, **changes) -> bench.Summary:
    fields = {
        "run_id": "t1",
        "strategy": "pessimistic",
        "seats": seats,
        "users_per_seat": users_per_seat,
        "created": seats,
        "conflicts": seats * (users_per_seat - 1),
        "errors": {},
        "p95_ms": 12.5,
        "p99_ms": 20.0,
        "rps": 100.0,
        "thresholds_failed": [],
    }
    return bench.Summary(**{**fields, **changes})


def _failed(report: bench.Report) -> set[str]:
    return {check.name for check in report.checks if not check.ok}


async def test_reset_makes_500_free_seats_and_can_run_again(engine, redis_client):
    first = await bench.reset(engine, redis_client)
    seat_ids = await _seat_ids(engine, first)
    await _execute(engine, "UPDATE seats SET version = 3 WHERE show_id = :s", s=first)
    await _book(engine, first, seat_ids[0], "k6-old-1")

    second = await bench.reset(engine, redis_client)

    assert second == first
    assert len(await _seat_ids(engine, first)) == 500
    for sql in (
        "SELECT count(*) FROM bookings WHERE show_id = :s",
        "SELECT count(*) FROM seats WHERE show_id = :s AND version <> 0",
    ):
        assert await _scalar(engine, sql, s=first) == 0
    assert (
        await _scalar(
            engine,
            "SELECT count(*) FROM shows WHERE name = :n",
            n=bench_repo.SHOW_NAME,
        )
        == 1
    )


async def test_reset_leaves_other_shows_alone(
    engine, redis_client: Redis, committed_show: CommittedShow
):
    other, seat = committed_show.show_id, committed_show.seat_ids[0]
    await _book(engine, other, seat, "someone")
    for user in ("k6-old-1", "a-real-user"):
        await _execute(
            engine,
            "INSERT INTO idempotency_keys (user_id, key, request_hash) "
            "VALUES (:u, 'key', 'hash')",
            u=user,
        )
    await _execute(
        engine,
        "INSERT INTO outbox (aggregate, event_type, payload) "
        "VALUES ('booking', 'booking.confirmed', jsonb_build_object('show_id', "
        "CAST(:s AS bigint)))",
        s=other,
    )
    await redis_client.set(seat_key(other, seat), "tok")
    show_id = await bench.reset(engine, redis_client)
    await redis_client.set(seat_key(show_id, 1), "tok")
    await redis_client.zadd(user_key(show_id, "u"), {"1": 1})

    await bench.reset(engine, redis_client)

    count = "SELECT count(*) FROM bookings WHERE show_id = :s"
    assert await _scalar(engine, count, s=other) == 1
    assert await _scalar(engine, "SELECT count(*) FROM outbox") == 1
    keys = "SELECT string_agg(user_id, ',') FROM idempotency_keys"
    assert await _scalar(engine, keys) == "a-real-user"
    assert await redis_client.exists(seat_key(other, seat)) == 1
    assert await redis_client.exists(seat_key(show_id, 1), user_key(show_id, "u")) == 0


@pytest.mark.parametrize("strategy", ["pessimistic", "optimistic"])
@pytest.mark.parametrize(("seats", "users_per_seat"), [(30, 2), (3, 20)])
async def test_verify_passes_a_real_burst(
    engine, redis_client, strategy, seats, users_per_seat
):
    show_id = await bench.reset(engine, redis_client)
    seat_ids = await _seat_ids(engine, show_id)
    await warm_pool(engine)
    world = CommittedShow(engine, show_id, seat_ids, 0)

    async with build_api(world, strategy, redis=redis_client) as api:

        async def book(i: int) -> int:
            user = f"k6-t1-{i}"
            response = await api.post(
                "/bookings",
                json={
                    "show_id": show_id,
                    "seat_ids": [seat_ids[i // users_per_seat]],
                    "user_id": user,
                },
                headers={"Idempotency-Key": user},
            )
            return response.status_code

        codes = await asyncio.gather(*(book(i) for i in range(seats * users_per_seat)))

    report = await bench.verify(
        engine,
        _summary(
            seats,
            users_per_seat,
            created=codes.count(201),
            conflicts=codes.count(409),
        ),
    )

    assert _failed(report) == set()
    assert report.ok
    assert (report.booked, report.available) == (seats, 500 - seats)


async def test_verify_catches_a_double_booking(engine, redis_client):
    show_id = await bench.reset(engine, redis_client)
    seat = (await _seat_ids(engine, show_id))[0]
    constraint = "uq_bookings_show_id_seat_id"
    await _execute(engine, f"ALTER TABLE bookings DROP CONSTRAINT {constraint}")
    try:
        await _book(engine, show_id, seat, "k6-t1-0")
        await _book(engine, show_id, seat, "k6-t1-1")

        report = await bench.verify(engine, _summary(1, 2, created=2, conflicts=0))

        assert "no seat is booked twice" in _failed(report)
        assert report.double_booked == [seat]
        assert not report.ok
    finally:
        await _execute(engine, "DELETE FROM bookings WHERE show_id = :s", s=show_id)
        await _execute(
            engine,
            f"ALTER TABLE bookings ADD CONSTRAINT {constraint} "
            "UNIQUE (show_id, seat_id)",
        )


async def test_verify_catches_a_201_with_no_booking(engine, redis_client):
    await bench.reset(engine, redis_client)

    report = await bench.verify(engine, _summary(2, 2))

    assert "every 201 has a booking row" in _failed(report)


async def test_verify_catches_bookings_left_over_from_another_run(engine, redis_client):
    show_id = await bench.reset(engine, redis_client)
    first, second = (await _seat_ids(engine, show_id))[:2]
    await _book(engine, show_id, first, "k6-t1-0")
    await _book(engine, show_id, second, "k6-earlier-0")

    report = await bench.verify(engine, _summary(1, 2))

    assert _failed(report) == {"exactly SEATS seats are booked"}


async def test_verify_catches_a_lost_seat(engine, redis_client):
    show_id = await bench.reset(engine, redis_client)
    seat = (await _seat_ids(engine, show_id))[-1]
    await _execute(engine, "DELETE FROM seats WHERE id = :s", s=seat)

    report = await bench.verify(engine, None)

    assert _failed(report) == {"the show has 500 seats", "booked + available = 500"}


async def test_verify_fails_on_errors_and_unsent_requests(engine, redis_client):
    await bench.reset(engine, redis_client)

    report = await bench.verify(
        engine, _summary(1, 3, created=0, conflicts=0, errors={"503": 2})
    )

    assert {"201s = SEATS", "409s = SEATS x (USERS_PER_SEAT - 1)"} <= _failed(report)
    assert {"no other errors", "every user is accounted for"} <= _failed(report)


async def test_verify_before_the_first_reset_says_what_to_do(engine):
    with pytest.raises(bench.BenchError, match="app.bench reset"):
        await bench.verify(engine, None)


def test_load_summary_reads_the_k6_file(tmp_path: Path):
    expected = _summary(50, 20, errors={"500": 1}, thresholds_failed=["p(95)<500"])
    path = tmp_path / "latest.json"
    path.write_text(
        json.dumps({**expected.__dict__, "metrics": {"ignored": 1}}), encoding="utf-8"
    )

    assert bench.load_summary(path) == expected


def test_load_summary_of_a_missing_file_says_what_to_do(tmp_path: Path):
    with pytest.raises(bench.BenchError, match="run k6 first"):
        bench.load_summary(tmp_path / "latest.json")


async def test_command_exit_codes(
    engine, redis_server_url, migrated_pg_url, redis_client, tmp_path, capsys
):
    settings = Settings(
        _env_file=None, database_url=migrated_pg_url, redis_url=redis_server_url
    )
    path = tmp_path / "latest.json"

    assert await bench.run(["reset"], settings) == 0
    path.write_text(json.dumps(_summary(1, 2).__dict__), encoding="utf-8")
    assert await bench.run(["verify", str(path)], settings) == 1
    assert await bench.run(["verify", "--db-only"], settings) == 0
    out = capsys.readouterr().out
    assert "FAIL" in out and "PASS" in out and "p99" in out
