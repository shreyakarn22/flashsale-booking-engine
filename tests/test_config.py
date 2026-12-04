from pathlib import Path

from app.config import Settings


def test_settings_load_from_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://a:b@127.0.0.1:5432/x")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6380/1")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    s = Settings(_env_file=None)

    assert s.database_url == "postgresql+asyncpg://a:b@127.0.0.1:5432/x"
    assert s.redis_url == "redis://127.0.0.1:6380/1"
    assert s.log_level == "DEBUG"


def test_settings_ignore_unrelated_variables_in_env_file(tmp_path: Path, monkeypatch):
    # The compose POSTGRES_* variables live in the same .env file.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "POSTGRES_USER=flashsale\n"
        "DATABASE_URL=postgresql+asyncpg://a:b@127.0.0.1:5432/x\n"
        "REDIS_URL=redis://127.0.0.1:6379/0\n"
    )

    s = Settings(_env_file=env_file)

    assert s.database_url.endswith("/x")
