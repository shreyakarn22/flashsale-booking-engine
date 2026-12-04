import httpx
from fastapi import FastAPI


def _add_test_routes(app: FastAPI) -> None:
    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret internal detail: password=hunter2")

    @app.get("/items/{item_id}")
    async def item(item_id: int):
        return {"item_id": item_id}


async def test_unknown_path_returns_json_404(client: httpx.AsyncClient):
    resp = await client.get("/no-such-path")

    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "not_found"
    assert set(body["error"]) >= {"code", "message", "request_id"}


async def test_validation_error_returns_json_422(
    app: FastAPI, client: httpx.AsyncClient
):
    _add_test_routes(app)

    resp = await client.get("/items/not-a-number")

    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "validation_error"
    assert set(body["error"]) >= {"code", "message", "request_id"}
    assert body["error"]["details"]  # which field failed and why


async def test_unhandled_exception_returns_500_without_leaking(
    app: FastAPI, client: httpx.AsyncClient
):
    _add_test_routes(app)

    resp = await client.get("/boom")

    assert resp.status_code == 500
    body = resp.json()
    assert body["error"]["code"] == "internal_error"
    assert set(body["error"]) >= {"code", "message", "request_id"}
    for leaked in ("hunter2", "RuntimeError", "Traceback", "boom"):
        assert leaked not in resp.text
