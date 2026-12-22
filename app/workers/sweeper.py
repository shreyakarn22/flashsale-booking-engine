"""Fail payment attempts that never got a result.

The payment becomes awaiting_retry, so the user can try again. If the success
webhook does arrive later it is still applied (see services/webhooks.py).
"""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.repositories import payments as repo

logger = logging.getLogger("app.sweeper")


async def sweep(
    sessions: async_sessionmaker[AsyncSession],
    *,
    timeout_seconds: float,
    limit: int = 100,
) -> int:
    """Fail attempts pending for longer than the timeout. Returns how many."""
    async with sessions() as db:
        stale = await repo.stale_attempts(db, timeout_seconds, limit)
    swept = 0
    # One short transaction each, so a lock is never held across payments.
    for attempt_id, payment_id in stale:
        async with sessions() as db:
            if await _fail(db, attempt_id, payment_id):
                swept += 1
            await db.commit()
    return swept


async def _fail(db: AsyncSession, attempt_id: uuid.UUID, payment_id: uuid.UUID) -> bool:
    payment = await repo.find_payment(db, payment_id)
    assert payment is not None
    # Lock order: hold, then payment (as POST /payments and the webhook do).
    await repo.lock_hold(db, payment.hold_id)
    payment = await repo.lock_payment(db, payment_id)
    attempt = await repo.find_attempt(db, attempt_id)
    assert payment is not None and attempt is not None
    if attempt.status != "pending":  # a result arrived meanwhile
        return False
    await repo.finish_attempt(db, attempt_id, "failed")
    if payment.status == "pending":
        await repo.set_payment_status(db, payment_id, "awaiting_retry")
    logger.warning("payment attempt timed out", extra={"attempt_id": str(attempt_id)})
    return True
