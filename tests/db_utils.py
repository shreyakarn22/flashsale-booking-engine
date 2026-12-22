"""Helpers for tests that need a real Postgres built by the Alembic migration."""

from pathlib import Path

from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

ROOT = Path(__file__).resolve().parent.parent

# The tables the initial migration must create (alembic_version is extra).
APP_TABLES = {
    "venues",
    "shows",
    "seats",
    "holds",
    "bookings",
    "payments",
    "payment_attempts",
    "processed_webhook_events",
    "outbox",
    "idempotency_keys",
}


def postgres_container() -> PostgresContainer:
    """A throwaway Postgres 16 whose URL uses the asyncpg driver."""
    return PostgresContainer("postgres:16", driver="asyncpg")


def alembic_config(url: str) -> Config:
    """An Alembic config pointed at `url` instead of the developer's .env."""
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    return config
