"""Start (or retry) the one payment of a hold.

The service never commits: the route does.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import HoldExpired, PaymentExists, SeatAlreadyBooked
from app.repositories import holds as holds_repo
from app.repositories import payments as repo
from app.repositories.seats import seat_states
from app.services.catalog import booking_fee
from app.services.idempotent_booking import IdempotencyKeyReused


@dataclass(frozen=True)
class StartedPayment:
    payment_id: uuid.UUID
    attempt_id: uuid.UUID
    amount_paise: int
    hold_expires_at: datetime


async def hold_owner(db: AsyncSession, redis: Redis, token: str) -> str | None:
    """The user_id behind a token, live or already recorded. For rate limiting."""
    live = await holds_repo.read_hold(redis, token)
    if live is not None:
        return live.user_id
    stored = await repo.find_hold(db, token)
    return stored.user_id if stored else None


async def start_payment(
    db: AsyncSession,
    redis: Redis,
    settings: Settings,
    *,
    token: str,
    key: str,
) -> StartedPayment:
    """Create the payment, replay it, or add an attempt after a failure.

    Raises HoldExpired, SeatAlreadyBooked, PaymentExists or IdempotencyKeyReused;
    the caller must roll back on any of them.
    """
    live = await holds_repo.read_hold(redis, token)
    # The key is looked up BEFORE the holds row. A committed payment always has
    # a committed hold, so the second read cannot miss what the first implied.
    # The other way round, a twin request committing in between looked like a
    # key used for a different hold.
    same_key = await repo.find_payment_by_key(db, key)
    stored = await repo.find_hold(db, token)
    if same_key is not None and (stored is None or same_key.hold_id != stored.id):
        raise IdempotencyKeyReused(key)

    if stored is None:
        if live is None:
            raise HoldExpired(token)
        await repo.add_hold(
            db,
            token=token,
            show_id=live.show_id,
            seat_ids=live.seat_ids,
            user_id=live.user_id,
            expires_at=datetime.fromtimestamp(live.expires_ms / 1000, UTC),
        )
        stored = await repo.find_hold(db, token)
        assert stored is not None

    # Locking the hold row makes concurrent requests for one hold take turns.
    hold = await repo.lock_hold(db, stored.id)
    assert hold is not None
    payment = await repo.lock_payment_of_hold(db, hold.id)

    if payment is not None:
        if payment.idempotency_key != key:
            raise PaymentExists(payment.id)
        if payment.status != "awaiting_retry":
            latest = (await repo.list_attempts(db, payment.id))[-1]
            return StartedPayment(
                payment.id, latest.id, payment.amount_paise, hold.expires_at
            )

    # A new attempt is only worth making while the seats are still ours.
    if live is None:
        raise HoldExpired(token)
    states = await seat_states(db, hold.show_id, hold.seat_ids)
    if states.booked:
        raise SeatAlreadyBooked(states.booked)

    if payment is None:
        prices = await repo.seat_prices(db, hold.show_id, hold.seat_ids)
        amount = sum(p + booking_fee(p, settings.booking_fee_bps) for p in prices)
        payment_id = await repo.insert_payment(
            db, hold_id=hold.id, amount_paise=amount, key=key
        )
        if payment_id is None:  # the key went to another hold just now
            raise IdempotencyKeyReused(key)
    else:
        payment_id, amount = payment.id, payment.amount_paise
        await repo.set_payment_status(db, payment_id, "pending")

    attempt_id = await repo.insert_attempt(db, payment_id)
    return StartedPayment(payment_id, attempt_id, amount, hold.expires_at)
