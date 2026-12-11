from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings. Real environment variables win over the .env file."""

    # extra="ignore": .env also holds the compose POSTGRES_* variables, which
    # the app does not use. Without this, pydantic would reject them.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str  # e.g. postgresql+asyncpg://user:pw@127.0.0.1:5432/db
    redis_url: str  # e.g. redis://127.0.0.1:6379/0
    log_level: str = "INFO"
    # How booking commits avoid double booking; see app/services/booking.py.
    booking_lock_strategy: Literal["pessimistic", "optimistic"] = "pessimistic"


@lru_cache
def get_settings() -> Settings:
    return Settings()
