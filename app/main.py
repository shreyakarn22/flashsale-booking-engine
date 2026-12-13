from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.bookings import router as bookings_router
from app.api.health import router as health_router
from app.api.shows import router as shows_router
from app.config import Settings, get_settings
from app.db import create_engine, create_redis, create_session_factory
from app.errors import register_error_handlers
from app.logging import RequestIdMiddleware, configure_logging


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
        try:
            yield
        finally:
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
    return app
