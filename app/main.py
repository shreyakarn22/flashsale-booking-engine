import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.bookings import router as bookings_router
from app.api.health import router as health_router
from app.api.holds import router as holds_router
from app.api.mock_gateway import router as mock_gateway_router
from app.api.payments import router as payments_router
from app.api.queue import router as queue_router
from app.api.shows import router as shows_router
from app.api.webhooks import router as webhooks_router
from app.config import Settings, get_settings
from app.db import create_engine, create_redis, create_session_factory
from app.errors import register_error_handlers
from app.logging import RequestIdMiddleware, configure_logging
from app.services.mock_gateway import post_webhook
from app.workers.admitter import run_admitter


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # The app owns these resources: created at startup, closed at shutdown.
        engine = create_engine(settings)
        redis = create_redis(settings)
        app.state.session_factory = create_session_factory(engine)
        app.state.redis = redis
        admitter = None
        if settings.admitter_enabled:
            admitter = asyncio.create_task(
                run_admitter(
                    redis,
                    per_second=settings.admit_per_second,
                    admit_ttl_seconds=settings.admit_ttl_seconds,
                )
            )
        try:
            yield
        finally:
            if admitter is not None:
                admitter.cancel()
                await asyncio.gather(admitter, return_exceptions=True)
            await redis.aclose()
            await engine.dispose()

    app = FastAPI(title="Flash-sale booking engine", lifespan=lifespan)
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    # Routes read the booking strategy from here, not from the .env cache.
    app.state.settings = settings
    app.include_router(health_router)
    app.include_router(shows_router)
    app.include_router(bookings_router)
    app.include_router(holds_router)
    app.include_router(queue_router)
    app.include_router(payments_router)
    app.include_router(webhooks_router)
    if settings.mock_gateway_enabled:
        app.state.webhook_sender = post_webhook  # tests replace this
        app.include_router(mock_gateway_router)
    return app
