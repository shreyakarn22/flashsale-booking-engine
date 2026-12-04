import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_redis, get_session

logger = logging.getLogger("app.health")
router = APIRouter()

# A hung dependency must not hang /health.
CHECK_TIMEOUT_SECONDS = 2.0


async def check_postgres(session: Annotated[AsyncSession, Depends(get_session)]) -> str:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await session.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        logger.warning("postgres health check failed", exc_info=True)
        return "error"


async def check_redis(redis: Annotated[Redis, Depends(get_redis)]) -> str:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await redis.ping()
        return "ok"
    except Exception:
        logger.warning("redis health check failed", exc_info=True)
        return "error"


@router.get("/health", responses={503: {"description": "A dependency is down"}})
async def health(
    postgres: Annotated[str, Depends(check_postgres)],
    redis: Annotated[str, Depends(check_redis)],
) -> JSONResponse:
    checks = {"postgres": postgres, "redis": redis}
    healthy = all(v == "ok" for v in checks.values())
    return JSONResponse(
        {"status": "ok" if healthy else "unavailable", "checks": checks},
        status_code=200 if healthy else 503,
    )
