"""The dev-only gateway: it signs a webhook and delivers it to our endpoint."""

import logging
import threading
import uuid
from collections.abc import AsyncIterator, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from redis.asyncio import Redis

from app.services.mock_gateway import post_webhook
from tests.conftest import CommittedShow, build_api
from tests.payment_utils import SECRET, start_payment


@pytest.fixture
async def api(
    committed_show: CommittedShow, redis_client: Redis
) -> AsyncIterator[httpx.AsyncClient]:
    async with build_api(
        committed_show,
        redis=redis_client,
        webhook_secret=SECRET,
        mock_gateway_enabled=True,
        mock_gateway_webhook_url="http://test/webhooks/payments",
    ) as client:
        # No server is listening in tests: deliver through the ASGI app instead.
        async def deliver(url: str, body: bytes, headers: dict[str, str]) -> None:
            resp = await client.post(url, content=body, headers=headers)
            resp.raise_for_status()

        client._transport.app.state.webhook_sender = deliver
        yield client


async def complete(client: httpx.AsyncClient, attempt_id: str, outcome: str):
    return await client.post(
        f"/mock-gateway/attempts/{attempt_id}/complete", json={"outcome": outcome}
    )


@pytest.mark.parametrize(
    ("outcome", "payment_status"),
    [("success", "succeeded"), ("fail", "awaiting_retry")],
)
async def test_completing_an_attempt_delivers_a_signed_webhook(
    api, committed_show: CommittedShow, outcome: str, payment_status: str
):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:2]
    )

    resp = await complete(api, started["gateway_session_id"], outcome)

    assert resp.status_code == 200
    assert resp.json() == {"outcome": outcome, "webhook_sent": True}
    payment = await api.get(f"/payments/{started['payment_id']}")
    assert payment.json()["status"] == payment_status


async def test_pending_forever_sends_nothing(api, committed_show: CommittedShow):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )

    resp = await complete(api, started["gateway_session_id"], "pending_forever")

    assert resp.json() == {"outcome": "pending_forever", "webhook_sent": False}
    payment = await api.get(f"/payments/{started['payment_id']}")
    assert payment.json()["status"] == "pending"


async def test_a_finished_attempt_cannot_be_completed_again(
    api, committed_show: CommittedShow
):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )
    await complete(api, started["gateway_session_id"], "fail")

    resp = await complete(api, started["gateway_session_id"], "success")

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "attempt_not_pending"


async def test_unknown_attempt_is_404(api):
    resp = await complete(api, str(uuid.uuid4()), "success")

    assert resp.status_code == 404


async def test_a_failed_delivery_is_502_and_logged(
    api, committed_show: CommittedShow, caplog: pytest.LogCaptureFixture
):
    started, _, _ = await start_payment(
        api, committed_show, committed_show.seat_ids[:1]
    )
    # The real sender, pointed at a port nothing listens on.
    app = api._transport.app
    app.state.webhook_sender = post_webhook
    app.state.settings.mock_gateway_webhook_url = "http://127.0.0.1:9/nothing"

    with caplog.at_level(logging.ERROR, logger="app.mock_gateway"):
        resp = await complete(api, started["gateway_session_id"], "success")

    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "webhook_delivery_failed"
    [record] = [r for r in caplog.records if r.name == "app.mock_gateway"]
    assert record.levelno == logging.ERROR and record.exc_info


async def test_the_mock_gateway_does_not_exist_unless_enabled(
    committed_show: CommittedShow, redis_client: Redis
):
    async with build_api(committed_show, redis=redis_client) as client:
        resp = await complete(client, str(uuid.uuid4()), "success")
        paths = (await client.get("/openapi.json")).json()["paths"]

    assert resp.status_code == 404
    assert not any(p.startswith("/mock-gateway") for p in paths)


def test_the_default_webhook_target_is_the_local_app(settings):
    assert settings.mock_gateway_enabled is False
    assert settings.mock_gateway_webhook_url == (
        "http://127.0.0.1:8000/webhooks/payments"
    )


# --- the real sender, against a real HTTP server -----------------------------


@pytest.fixture
def server() -> Iterator[tuple[str, list, list[int]]]:
    """A throwaway HTTP server: (base url, requests seen, status to answer)."""
    seen: list = []
    status = [200]

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            seen.append((self.path, dict(self.headers), self.rfile.read(length)))
            self.send_response(status[0])
            self.end_headers()

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}", seen, status
    finally:
        httpd.shutdown()
        httpd.server_close()


async def test_the_sender_posts_the_exact_body_and_headers(server):
    url, seen, _ = server

    await post_webhook(f"{url}/hook", b'{"a":1}', {"X-Webhook-Signature": "abc"})

    [(path, headers, body)] = seen
    assert (path, body) == ("/hook", b'{"a":1}')
    assert {k.lower(): v for k, v in headers.items()}["x-webhook-signature"] == "abc"


async def test_the_sender_raises_on_a_non_2xx_answer(server):
    url, _, status = server
    status[0] = 500

    with pytest.raises(OSError):
        await post_webhook(f"{url}/hook", b"{}", {})
