from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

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
                await c.execute(
                    text("DELETE FROM bookings WHERE show_id = ANY(:ids)"), params
                )
                await c.execute(
                    text("DELETE FROM seats WHERE show_id = ANY(:ids)"), params
                )
                await c.execute(text("DELETE FROM shows WHERE id = ANY(:ids)"), params)
                await c.execute(text("DELETE FROM venues WHERE id = :v"), params)
        await engine.dispose()
