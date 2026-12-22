"""Celery wiring: the Beat schedule and the tasks it runs (no worker needed)."""

import pytest
from redis import Redis as SyncRedis

from app.config import Settings
from app.workers import tasks


@pytest.fixture
def worker_settings(redis_server_url: str, monkeypatch) -> Settings:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@127.0.0.1:5432/unused",
        redis_url=redis_server_url,
        admit_per_second=2,
    )
    monkeypatch.setattr(tasks, "get_settings", lambda: settings)
    return settings


@pytest.fixture
def sync_redis(redis_server_url: str):
    client = SyncRedis.from_url(redis_server_url, decode_responses=True)
    client.flushdb()
    yield client
    client.flushdb()
    client.close()


def test_beat_runs_the_admitter_every_second(worker_settings):
    app = tasks.make_celery(worker_settings)

    entry = app.conf.beat_schedule["admit"]

    assert entry["task"] == tasks.admit.name
    assert entry["schedule"] == 1.0
    # A tick that waited longer than one interval is dropped, not piled up.
    assert entry["options"]["expires"] == 1.0
    assert app.conf.broker_url == worker_settings.redis_url


def test_the_admit_task_admits_from_the_queue(worker_settings, sync_redis):
    sync_redis.zadd("queue:7", {"ann": 1, "bob": 2, "cat": 3})
    sync_redis.sadd("queues:active", 7)

    tasks.admit()

    assert sync_redis.zrange("queue:7", 0, -1) == ["cat"]
    assert sync_redis.exists("admitted:7:ann", "admitted:7:bob") == 2


def test_the_app_no_longer_admits_by_itself():
    assert "admitter_enabled" not in Settings.model_fields


def test_every_scheduled_name_is_a_registered_task(worker_settings):
    app = tasks.make_celery(worker_settings)
    app.finalize()

    names = {entry["task"] for entry in app.conf.beat_schedule.values()}

    assert names == {
        "admit",
        "publish_outbox",
        "expire_holds",
        "sweep_payments",
        "delete_old_keys",
    }
    assert names <= set(app.tasks)


@pytest.mark.parametrize(
    "task",
    ["publish_outbox", "expire_holds", "sweep_payments", "delete_old_keys"],
)
def test_each_task_runs_against_real_services(
    task, worker_settings, sync_redis, migrated_pg_url, monkeypatch
):
    settings = worker_settings.model_copy(update={"database_url": migrated_pg_url})
    monkeypatch.setattr(tasks, "get_settings", lambda: settings)

    getattr(tasks, task)()  # raises if the wiring is wrong
