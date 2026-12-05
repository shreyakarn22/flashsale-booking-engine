from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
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
