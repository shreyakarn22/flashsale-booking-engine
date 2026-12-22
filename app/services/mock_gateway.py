"""A fake payment gateway for development. Never enable it in production.

It does what a real gateway does: sends a signed webhook over HTTP to our
endpoint. Standard library only, so the app needs no HTTP client dependency.
"""

import asyncio
import json
import time
import urllib.request
import uuid

from app.services.webhooks import sign

TIMEOUT_SECONDS = 10


def build_webhook(
    secret: str, attempt_id: uuid.UUID, *, succeeded: bool
) -> tuple[bytes, dict[str, str]]:
    """The signed body and headers of one gateway event."""
    body = json.dumps(
        {
            "event_id": f"evt_{uuid.uuid4().hex}",
            "type": "payment.succeeded" if succeeded else "payment.failed",
            "attempt_id": str(attempt_id),
        }
    ).encode()
    timestamp = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Timestamp": timestamp,
        "X-Webhook-Signature": sign(secret, timestamp, body),
    }
    return body, headers


async def post_webhook(url: str, body: bytes, headers: dict[str, str]) -> None:
    """POST it. Raises OSError (URLError, HTTPError) unless the answer is 2xx."""
    # In a thread: urllib blocks, and the event loop must stay free to serve
    # the very request this sends.
    await asyncio.to_thread(_post, url, body, headers)


def _post(url: str, body: bytes, headers: dict[str, str]) -> None:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    # No proxy: a system proxy must not get between the app and itself.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=TIMEOUT_SECONDS):
        pass
