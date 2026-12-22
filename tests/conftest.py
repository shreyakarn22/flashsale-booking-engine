import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
import pytest
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from testcontainers.community.redis import RedisContainer

from alembic import command
from app.config import Settings
from app.main import create_app
from tests.db_utils import alembic_config, postgres_container


@pytest.fixture
def settings() -> Settings:
    # _env_file=None: tests must not depend on the developer's local .env.
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@127.0.0.1:5432/test",
        redis_url="redis://127.0.0.1:6379/0",
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    # raise_app_exceptions=False: behave like a real server, which turns an
    # unhandled exception into a 500 response instead of crashing the client.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture(scope="session")
def migrated_pg_url() -> Iterator[str]:
    """A fresh Postgres 16 container with `alembic upgrade head` already run.

    Session scoped: the container starts once, and only if a test asks for it.
    This is a plain (sync) fixture on purpose: Alembic's async env.py calls
    asyncio.run(), which cannot run inside pytest-asyncio's event loop.
    """
    with postgres_container() as pg:
        url = pg.get_connection_url()
        command.upgrade(alembic_config(url), "head")
        yield url


@pytest.fixture
async def conn(migrated_pg_url: str) -> AsyncIterator[AsyncConnection]:
    """A connection inside a transaction that is always rolled back.

    Tests insert what they need; nothing leaks into the next test.
    """
    engine = create_async_engine(migrated_pg_url, poolclass=NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()
    await engine.dispose()


@pytest.fixture(scope="session")
def redis_server_url() -> Iterator[str]:
    """A throwaway Redis 7 container, started once and only if a test asks."""
    with RedisContainer("redis:7") as container:
        host = container.get_container_host_ip()
        yield f"redis://{host}:{container.get_exposed_port(6379)}/0"


@pytest.fixture
async def redis_client(redis_server_url: str) -> AsyncIterator[Redis]:
    """A client on the shared container, with an empty database per test."""
    client = Redis.from_url(redis_server_url)
    await client.flushdb()
    try:
        yield client
    finally:
        await client.flushdb()
        await client.aclose()


@dataclass(frozen=True)
class CommittedShow:
    """A show whose rows are really committed, plus the engine that made them."""

    engine: AsyncEngine
    show_id: int
    seat_ids: list[int]  # 20 seats of `show_id`, in id order
    other_show_seat_id: int  # a seat that belongs to a different show


@pytest.fixture
async def committed_show(migrated_pg_url: str) -> AsyncIterator[CommittedShow]:
    """Committed data on many connections, for the concurrency tests.

    Unlike `conn`, nothing is rolled back, so the fixture deletes its own rows
    afterwards. The pool is capped at 40 connections (Postgres allows 100) and
    does not overflow, so 100 concurrent tasks queue for a connection.
    """
    engine = create_async_engine(
        migrated_pg_url, pool_size=40, max_overflow=0, pool_timeout=120
    )
    venue_id = show_ids = None
    try:
        async with engine.begin() as c:
            venue_id = (
                await c.execute(
                    text("INSERT INTO venues (name) VALUES ('Test venue') RETURNING id")
                )
            ).scalar_one()
            show_ids = [
                (
                    await c.execute(
                        text(
                            "INSERT INTO shows (venue_id, name, starts_at) "
                            "VALUES (:v, :n, now() + interval '30 days') RETURNING id"
                        ),
                        {"v": venue_id, "n": name},
                    )
                ).scalar_one()
                for name in ("Main show", "Other show")
            ]
            seat_ids = sorted(
                (
                    await c.execute(
                        text(
                            "INSERT INTO seats (show_id, seat_no, tier, price_paise) "
                            "SELECT :s, 'S' || g, 'gold', 250000 "
                            "FROM generate_series(1, 20) AS g RETURNING id"
                        ),
                        {"s": show_ids[0]},
                    )
                ).scalars()
            )
            other_seat = (
                await c.execute(
                    text(
                        "INSERT INTO seats (show_id, seat_no, tier, price_paise) "
                        "VALUES (:s, 'X1', 'gold', 250000) RETURNING id"
                    ),
                    {"s": show_ids[1]},
                )
            ).scalar_one()
        yield CommittedShow(engine, show_ids[0], seat_ids, other_seat)
    finally:
        if show_ids:
            async with engine.begin() as c:
                params = {"ids": show_ids, "v": venue_id}
                # The API tests leave idempotency keys behind; the container is
                # throwaway, so clear them all.
                await c.execute(text("DELETE FROM idempotency_keys"))
                await c.execute(text("DELETE FROM outbox"))
                await c.execute(text("DELETE FROM processed_webhook_events"))
                await c.execute(
                    text("DELETE FROM bookings WHERE show_id = ANY(:ids)"), params
                )
                # Payments hang off holds, attempts off payments.
                holds = "SELECT id FROM holds WHERE show_id = ANY(:ids)"
                payments = f"SELECT id FROM payments WHERE hold_id IN ({holds})"
                await c.execute(
                    text(
                        f"DELETE FROM payment_attempts WHERE payment_id IN ({payments})"
                    ),
                    params,
                )
                await c.execute(
                    text(f"DELETE FROM payments WHERE hold_id IN ({holds})"), params
                )
                await c.execute(
                    text("DELETE FROM holds WHERE show_id = ANY(:ids)"), params
                )
                await c.execute(
                    text("DELETE FROM seats WHERE show_id = ANY(:ids)"), params
                )
                await c.execute(text("DELETE FROM shows WHERE id = ANY(:ids)"), params)
                await c.execute(text("DELETE FROM venues WHERE id = :v"), params)
        await engine.dispose()


async def warm_pool(engine: AsyncEngine, size: int = 40) -> None:
    """Open `size` connections at once, then give them all back.

    A cold pool opens connections one by one while requests wait, which hides
    races. After this, every request finds a ready connection and they overlap.
    """
    conns = await asyncio.gather(*(engine.connect() for _ in range(size)))
    for c in conns:
        await c.close()


@asynccontextmanager
async def build_api(
    world: CommittedShow,
    strategy: str = "pessimistic",
    *,
    redis: Redis,
    **overrides,
) -> AsyncIterator[httpx.AsyncClient]:
    """The real ASGI app, wired to the committed test database and a Redis.

    ASGITransport does not run the lifespan, so the session factory and Redis
    client the lifespan would create are set by hand. `overrides` are extra
    Settings fields. The rate limiter is off unless a test turns it on.
    """
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@127.0.0.1:5432/unused",
        redis_url="redis://127.0.0.1:6379/0",
        booking_lock_strategy=strategy,
        **{"rate_limit_enabled": False, **overrides},
    )
    app = create_app(settings)
    app.state.session_factory = async_sessionmaker(world.engine, expire_on_commit=False)
    app.state.redis = redis
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def api(
    committed_show: CommittedShow, redis_client: Redis
) -> AsyncIterator[httpx.AsyncClient]:
    async with build_api(committed_show, redis=redis_client) as c:
        yield c
