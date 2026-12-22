"""Helpers shared by the payment, webhook and mock gateway tests."""

import hashlib
import hmac
import json
import time
import uuid

import httpx
from sqlalchemy import text

from tests.conftest import CommittedShow
from tests.hold_utils import fresh_key, post_hold

SECRET = "test-webhook-secret"
ALL_IN = 275_000  # committed_show seats cost 250000 paise, plus the 10% fee


async def hold_token(
    client: httpx.AsyncClient, w: CommittedShow, seats: list[int], user: str = "u1"
) -> str:
    resp = await post_hold(client, w, seats, user)
    assert resp.status_code == 201, resp.text
    return resp.json()["token"]


async def post_payment(
    client: httpx.AsyncClient, token: str, key: str | None = None
) -> httpx.Response:
    return await client.post(
        "/payments",
        json={"hold_token": token},
        headers={"Idempotency-Key": key or fresh_key()},
    )


async def start_payment(
    client: httpx.AsyncClient,
    w: CommittedShow,
    seats: list[int],
    user: str = "u1",
) -> tuple[dict, str, str]:
    """Hold the seats and start paying: (response body, token, key)."""
    token = await hold_token(client, w, seats, user)
    key = fresh_key()
    resp = await post_payment(client, token, key)
    assert resp.status_code == 201, resp.text
    return resp.json(), token, key


def signed(body: bytes, *, secret: str = SECRET, timestamp: int | None = None) -> dict:
    """Webhook headers, built independently of the application's own code."""
    ts = str(int(time.time()) if timestamp is None else timestamp)
    mac = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256)
    return {
        "X-Webhook-Timestamp": ts,
        "X-Webhook-Signature": mac.hexdigest(),
        "Content-Type": "application/json",
    }


def event_body(attempt_id: str, outcome: str, event_id: str | None = None) -> bytes:
    return json.dumps(
        {
            "event_id": event_id or f"evt_{uuid.uuid4().hex}",
            "type": f"payment.{outcome}",
            "attempt_id": attempt_id,
        }
    ).encode()


async def send_event(
    client: httpx.AsyncClient,
    attempt_id: str,
    outcome: str,  # "succeeded" | "failed"
    event_id: str | None = None,
    *,
    timestamp: int | None = None,
) -> httpx.Response:
    body = event_body(attempt_id, outcome, event_id)
    return await client.post(
        "/webhooks/payments",
        content=body,
        headers=signed(body, timestamp=timestamp),
    )


async def scalar(w: CommittedShow, sql: str, **params):
    async with w.engine.connect() as c:
        return (await c.execute(text(sql), params)).scalar_one()


async def payment_count(w: CommittedShow) -> int:
    return await scalar(w, "SELECT count(*) FROM payments")


async def attempt_statuses(w: CommittedShow, payment_id: str) -> list[str]:
    async with w.engine.connect() as c:
        rows = await c.execute(
            text(
                "SELECT status FROM payment_attempts WHERE payment_id = :p "
                "ORDER BY created_at"
            ),
            {"p": payment_id},
        )
        return list(rows.scalars())


async def outbox_rows(w: CommittedShow) -> list:
    async with w.engine.connect() as c:
        rows = await c.execute(
            text("SELECT aggregate, event_type, payload, published_at FROM outbox")
        )
        return list(rows)
