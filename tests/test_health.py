import httpx
from fastapi import FastAPI

from app.api.health import check_postgres, check_redis


async def _ok() -> str:
    return "ok"


async def _fail() -> str:
    return "error"


async def test_health_200_when_both_checks_pass(
    app: FastAPI, client: httpx.AsyncClient
):
    app.dependency_overrides[check_postgres] = _ok
    app.dependency_overrides[check_redis] = _ok

    resp = await client.get("/health")

    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "checks": {"postgres": "ok", "redis": "ok"},
    }


async def test_health_503_names_failing_redis(app: FastAPI, client: httpx.AsyncClient):
    app.dependency_overrides[check_postgres] = _ok
    app.dependency_overrides[check_redis] = _fail

    resp = await client.get("/health")

    assert resp.status_code == 503
    assert resp.json() == {
        "status": "unavailable",
        "checks": {"postgres": "ok", "redis": "error"},
    }


async def test_health_503_names_failing_postgres(
    app: FastAPI, client: httpx.AsyncClient
):
    app.dependency_overrides[check_postgres] = _fail
    app.dependency_overrides[check_redis] = _ok

    resp = await client.get("/health")

    assert resp.status_code == 503
    assert resp.json()["checks"] == {"postgres": "error", "redis": "ok"}


class _BrokenSession:
    async def execute(self, *_args, **_kwargs):
        raise ConnectionError("db down")


class _BrokenRedis:
    async def ping(self):
        raise ConnectionError("redis down")


async def test_check_postgres_reports_error_when_query_raises():
    assert await check_postgres(_BrokenSession()) == "error"


async def test_check_redis_reports_error_when_ping_raises():
    assert await check_redis(_BrokenRedis()) == "error"
