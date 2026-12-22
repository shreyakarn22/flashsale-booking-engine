"""The Celery app, its Beat schedule and the tasks.

Celery calls plain functions, but the code that does the work is async. Each
task runs it with asyncio.run and opens its own connections: an asyncio
connection belongs to the event loop that made it, and every run has a new one.

The work itself lives in ordinary async functions elsewhere, so tests can call
it without a worker.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

from celery import Celery, shared_task
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import Settings, get_settings
from app.db import create_redis, create_session_factory
from app.services import seat_events
from app.workers import admitter, cleanup, outbox_publisher, sweeper


@dataclass(frozen=True)
class Resources:
    settings: Settings
    sessions: async_sessionmaker[AsyncSession]
    redis: Redis


@asynccontextmanager
async def resources(settings: Settings) -> AsyncIterator[Resources]:
    # NullPool: nothing is kept open once the task is done.
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    redis = create_redis(settings)
    try:
        yield Resources(settings, create_session_factory(engine), redis)
    finally:
        await redis.aclose()
        await engine.dispose()


def run(job: Callable[[Resources], Awaitable[None]]) -> None:
    async def main() -> None:
        async with resources(get_settings()) as res:
            await job(res)

    asyncio.run(main())


@shared_task(name="admit")
def admit() -> None:
    async def job(res: Resources) -> None:
        await admitter.tick(
            res.redis,
            per_second=res.settings.admit_per_second,
            admit_ttl_seconds=res.settings.admit_ttl_seconds,
        )

    run(job)


@shared_task(name="publish_outbox")
def publish_outbox() -> None:
    async def job(res: Resources) -> None:
        await outbox_publisher.publish_batch(
            res.sessions,
            res.redis,
            batch_size=res.settings.outbox_batch_size,
            max_attempts=res.settings.outbox_max_attempts,
            backoff_seconds=res.settings.outbox_backoff_seconds,
        )

    run(job)


@shared_task(name="expire_holds")
def expire_holds() -> None:
    async def job(res: Resources) -> None:
        await seat_events.announce_expired(res.sessions, res.redis)

    run(job)


@shared_task(name="sweep_payments")
def sweep_payments() -> None:
    async def job(res: Resources) -> None:
        await sweeper.sweep(
            res.sessions,
            timeout_seconds=res.settings.payment_pending_timeout_seconds,
        )

    run(job)


@shared_task(name="delete_old_keys")
def delete_old_keys() -> None:
    async def job(res: Resources) -> None:
        await cleanup.delete_old_keys(
            res.sessions, ttl_seconds=res.settings.idempotency_ttl_seconds
        )

    run(job)


# Beat entry name -> (task, seconds between runs).
SCHEDULE: dict[str, tuple[str, float]] = {
    "admit": ("admit", 1.0),
    "publish-outbox": ("publish_outbox", 1.0),
    "expire-holds": ("expire_holds", 1.0),
    "sweep-payments": ("sweep_payments", 10.0),
    "delete-old-keys": ("delete_old_keys", 3600.0),
}


def make_celery(settings: Settings) -> Celery:
    app = Celery("flashsale", broker=settings.redis_url)
    app.conf.update(
        # Nothing reads task results, so there is no result backend.
        task_ignore_result=True,
        broker_connection_retry_on_startup=True,
        timezone="UTC",
        beat_schedule={
            name: {
                "task": task,
                "schedule": seconds,
                # If the worker was down, old ticks are thrown away.
                "options": {"expires": seconds},
            }
            for name, (task, seconds) in SCHEDULE.items()
        },
    )
    return app
