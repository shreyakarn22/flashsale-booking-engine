"""SQL for the idempotency_keys table. The insert IS the guard."""

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IdempotencyKey


@dataclass(frozen=True)
class StoredKey:
    request_hash: str
    response_body: str | None


async def claim_key(
    db: AsyncSession, user_id: str, key: str, request_hash: str
) -> bool:
    """Try to become the owner of (user_id, key). True if this call inserted it.

    INSERT ... ON CONFLICT DO NOTHING is one atomic statement. If another
    transaction has inserted the same key but not finished, Postgres makes
    this statement wait for it. When it commits, nothing is inserted here
    (False); when it rolls back, the insert goes through (True).
    """
    stmt = (
        insert(IdempotencyKey)
        .values(user_id=user_id, key=key, request_hash=request_hash)
        .on_conflict_do_nothing(index_elements=["user_id", "key"])
        .returning(IdempotencyKey.key)
    )
    return (await db.execute(stmt)).first() is not None


async def get_key(db: AsyncSession, user_id: str, key: str) -> StoredKey | None:
    stmt = select(IdempotencyKey.request_hash, IdempotencyKey.response_body).where(
        IdempotencyKey.user_id == user_id, IdempotencyKey.key == key
    )
    row = (await db.execute(stmt)).first()
    return StoredKey(row.request_hash, row.response_body) if row else None


async def store_response(
    db: AsyncSession, user_id: str, key: str, response_body: str
) -> None:
    stmt = (
        update(IdempotencyKey)
        .where(IdempotencyKey.user_id == user_id, IdempotencyKey.key == key)
        .values(response_body=response_body)
    )
    await db.execute(stmt)


async def delete_older_than(db: AsyncSession, seconds: float) -> int:
    cutoff = func.now() - timedelta(seconds=seconds)
    stmt = delete(IdempotencyKey).where(IdempotencyKey.created_at < cutoff)
    return (await db.execute(stmt)).rowcount
