"""The migration itself: it must go up, down and up again, and match the models.

Each test builds its own container so that downgrading cannot disturb the
shared one used by the constraint tests.
"""

import asyncio
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from alembic import command
from tests.db_utils import APP_TABLES, alembic_config, postgres_container


@pytest.fixture
async def fresh_engine() -> AsyncIterator[tuple[AsyncEngine, str]]:
    # An async fixture, but the container start-up is plain blocking code.
    with postgres_container() as pg:
        url = pg.get_connection_url()
        engine = create_async_engine(url, poolclass=NullPool)
        yield engine, url
        await engine.dispose()


async def table_names(engine: AsyncEngine) -> set[str]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        return {name for (name,) in rows}


async def run_alembic(func, url: str, *args: str) -> None:
    # env.py calls asyncio.run(), so it must run outside this test's event loop.
    await asyncio.to_thread(func, alembic_config(url), *args)


async def test_upgrade_creates_the_tables(fresh_engine):
    engine, url = fresh_engine

    await run_alembic(command.upgrade, url, "head")

    assert await table_names(engine) == APP_TABLES | {"alembic_version"}


async def test_upgrade_downgrade_upgrade_round_trip(fresh_engine):
    engine, url = fresh_engine

    await run_alembic(command.upgrade, url, "head")
    await run_alembic(command.downgrade, url, "base")
    # Alembic keeps its own bookkeeping table, but it must be empty.
    assert await table_names(engine) == {"alembic_version"}
    async with engine.connect() as connection:
        rows = await connection.execute(text("SELECT count(*) FROM alembic_version"))
        assert rows.scalar_one() == 0

    await run_alembic(command.upgrade, url, "head")
    assert await table_names(engine) == APP_TABLES | {"alembic_version"}


async def test_migration_matches_the_models(fresh_engine):
    # `alembic check` raises if autogenerate would still produce changes, i.e.
    # if the models and the hand-reviewed migration have drifted apart.
    _, url = fresh_engine

    await run_alembic(command.upgrade, url, "head")
    await run_alembic(command.check, url)
