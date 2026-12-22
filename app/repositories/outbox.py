"""SQL for the webhook replay guard and the outbox."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxEvent, ProcessedWebhookEvent


async def claim_event(db: AsyncSession, event_id: str) -> bool:
    """Remember this gateway event. False if it was already handled.

    Like claim_key in idempotency.py: if another transaction has inserted the
    same id and not finished, Postgres makes this insert wait for it.
    """
    stmt = (
        insert(ProcessedWebhookEvent)
        .values(event_id=event_id)
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(ProcessedWebhookEvent.event_id)
    )
    return (await db.execute(stmt)).first() is not None


async def add_event(
    db: AsyncSession, *, aggregate: str, event_type: str, payload: dict[str, Any]
) -> None:
    """Queue an event in the caller's transaction (the worker publishes it)."""
    await db.execute(
        insert(OutboxEvent).values(
            aggregate=aggregate, event_type=event_type, payload=payload
        )
    )


@dataclass(frozen=True)
class PendingEvent:
    id: int
    event_type: str
    payload: dict[str, Any]
    attempts: int


async def claim_batch(db: AsyncSession, limit: int) -> list[PendingEvent]:
    """Lock the oldest due rows that no other transaction holds."""
    stmt = (
        select(
            OutboxEvent.id,
            OutboxEvent.event_type,
            OutboxEvent.payload,
            OutboxEvent.attempts,
        )
        .where(
            OutboxEvent.published_at.is_(None),
            OutboxEvent.dead_lettered_at.is_(None),
            or_(
                OutboxEvent.next_attempt_at.is_(None),
                OutboxEvent.next_attempt_at <= func.now(),
            ),
        )
        .order_by(OutboxEvent.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return [PendingEvent(*row) for row in await db.execute(stmt)]


async def mark_published(db: AsyncSession, event_id: int) -> None:
    await db.execute(
        update(OutboxEvent)
        .where(OutboxEvent.id == event_id)
        .values(published_at=func.clock_timestamp())
    )


async def mark_failed(
    db: AsyncSession,
    event_id: int,
    *,
    attempts: int,
    error: str,
    retry_in: float | None,
) -> None:
    """Record a failed try. `retry_in=None` means give up (dead letter)."""
    if retry_in is None:
        when = {"dead_lettered_at": func.clock_timestamp()}
    else:
        when = {"next_attempt_at": func.now() + timedelta(seconds=retry_in)}
    await db.execute(
        update(OutboxEvent)
        .where(OutboxEvent.id == event_id)
        .values(attempts=attempts, last_error=error, **when)
    )
