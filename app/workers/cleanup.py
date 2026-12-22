"""Delete idempotency keys past their time to live.

After that, a request reusing the key counts as new. Only POST /bookings keys
are here; a payment's key is part of the payment and stays.
"""

import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.repositories import idempotency as repo

logger = logging.getLogger("app.cleanup")


async def delete_old_keys(
    sessions: async_sessionmaker[AsyncSession], *, ttl_seconds: float
) -> int:
    async with sessions() as db:
        deleted = await repo.delete_older_than(db, ttl_seconds)
        await db.commit()
    if deleted:
        logger.info("old idempotency keys deleted", extra={"count": deleted})
    return deleted
