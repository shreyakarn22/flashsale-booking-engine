"""The payment gateway's webhook: check who sent it, then apply the result.

Three layers stop one payment result being applied twice:
1. the event id is stored (same delivery again -> "duplicate"),
2. the result only applies to an attempt that is still pending, or a success
   to one marked failed (any other event about a finished one -> "ignored"),
3. the database: one succeeded attempt per payment, one booking per seat.

The service never commits: the route does, so the event id, the bookings, the
payment state and the outbox row are saved together or not at all.
"""

import hashlib
import hmac
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Literal

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import SeatAlreadyBooked, UnknownAttempt
from app.repositories import holds as holds_repo
from app.repositories import outbox as outbox_repo
from app.repositories import payments as repo
from app.services.booking import book_seats

logger = logging.getLogger("app.webhooks")


def webhook_secret(settings: Settings) -> str | None:
    """The shared secret, or None if unset (an empty value counts as unset)."""
    secret = settings.webhook_secret
    return (secret.get_secret_value() or None) if secret else None


def sign(secret: str, timestamp: str, body: bytes) -> str:
    """Hex HMAC-SHA256 over "timestamp.body"."""
    message = timestamp.encode() + b"." + body
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def is_authentic(
    secret: str,
    *,
    timestamp: str | None,
    signature: str | None,
    body: bytes,
    tolerance_seconds: int,
    now: float | None = None,
) -> bool:
    """Signed with our secret, and signed recently.

    The timestamp is inside the signature, so an attacker who records a real
    webhook cannot give it a newer timestamp.
    """
    if timestamp is None or signature is None:
        return False
    # compare_digest takes the same time wherever the first wrong byte is.
    expected = sign(secret, timestamp, body)
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        return False
    try:
        sent_at = int(timestamp)
    except ValueError:
        return False
    current = time.time() if now is None else now
    return abs(current - sent_at) <= tolerance_seconds


@dataclass(frozen=True)
class WebhookResult:
    outcome: Literal["processed", "duplicate", "ignored"]
    # Redis hold to release AFTER the commit, if the payment is finished.
    release_token: str | None = None
    # Set when nothing was booked: of the seats released, those not in here
    # are free again and listeners must be told.
    seats_lost: list[int] | None = None


async def process_event(
    db: AsyncSession,
    redis: Redis,
    settings: Settings,
    *,
    event_id: str,
    succeeded: bool,
    attempt_id: uuid.UUID,
) -> WebhookResult:
    """Apply one gateway result. Raises UnknownAttempt (roll back on it)."""
    if not await outbox_repo.claim_event(db, event_id):
        return WebhookResult("duplicate")

    attempt = await repo.find_attempt(db, attempt_id)
    if attempt is None:
        raise UnknownAttempt(attempt_id)
    payment = await repo.find_payment(db, attempt.payment_id)
    assert payment is not None
    # Lock order: hold, then payment (same as POST /payments).
    hold = await repo.lock_hold(db, payment.hold_id)
    payment = await repo.lock_payment(db, payment.id)
    assert hold is not None and payment is not None
    # Read again now that nobody else can change it.
    attempt = await repo.find_attempt(db, attempt_id)
    assert attempt is not None
    # A success for a "failed" attempt is real money (the sweeper gave up
    # before the gateway answered), so it is applied. Nothing else is.
    late_success = succeeded and attempt.status == "failed"
    if attempt.status != "pending" and not late_success:
        logger.info(
            "webhook for a finished attempt ignored",
            extra={"attempt_id": str(attempt_id), "attempt_status": attempt.status},
        )
        return WebhookResult("ignored")

    if not succeeded:
        # The hold is left alone: its timer keeps running and the user retries.
        await repo.finish_attempt(db, attempt_id, "failed")
        await repo.set_payment_status(db, payment.id, "awaiting_retry")
        return WebhookResult("processed")

    others = [a for a in await repo.list_attempts(db, payment.id) if a.id != attempt_id]
    if any(a.status == "succeeded" for a in others):
        # Charged twice. The first success stands; this money goes back.
        await repo.finish_attempt(db, attempt_id, "needs_refund")
        logger.warning(
            "charged twice, this attempt needs a refund",
            extra={"payment_id": str(payment.id), "attempt_id": str(attempt_id)},
        )
        return WebhookResult("processed")
    for other in others:
        if other.status == "pending":  # nothing left for a newer try to pay for
            await repo.finish_attempt(db, other.id, "failed")

    # The money was taken, so the attempt succeeded whatever happens to the seats.
    await repo.finish_attempt(db, attempt_id, "succeeded")
    rows = None
    taken = await _held_by_others(redis, hold)
    if not taken:
        try:
            rows = await book_seats(
                db,
                show_id=hold.show_id,
                seat_ids=hold.seat_ids,
                user_id=hold.user_id,
                strategy=settings.booking_lock_strategy,
                payment_id=payment.id,
            )
        except SeatAlreadyBooked as exc:
            taken = list(exc.seat_ids)

    if rows is None:
        logger.warning(
            "paid but seats are gone, payment needs a refund",
            extra={"payment_id": str(payment.id), "seat_ids": taken},
        )
        await repo.set_payment_status(db, payment.id, "needs_refund")
        return WebhookResult("processed", release_token=hold.token, seats_lost=taken)

    await repo.set_payment_status(db, payment.id, "succeeded")
    await repo.consume_hold(db, hold.id)
    await outbox_repo.add_event(
        db,
        aggregate="booking",
        event_type="booking.confirmed",
        payload={
            "payment_id": str(payment.id),
            "booking_ids": [str(r.id) for r in rows],
            "show_id": hold.show_id,
            "seat_ids": [r.seat_id for r in rows],
            "user_id": hold.user_id,
        },
    )
    return WebhookResult("processed", release_token=hold.token)


async def _held_by_others(redis: Redis, hold: repo.HoldRow) -> list[int]:
    """Seats somebody else is holding now (only possible if ours ran out)."""
    try:
        return await holds_repo.seats_held_by_others(
            redis, hold.show_id, hold.seat_ids, hold.token
        )
    except (RedisError, OSError):
        # The user has paid. Postgres' UNIQUE still prevents a double booking.
        logger.warning("could not check holds, booking anyway", exc_info=True)
        return []
