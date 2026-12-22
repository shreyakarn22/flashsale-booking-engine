"""SQL for the webhook replay guard and the outbox. Nothing publishes yet."""

from typing import Any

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
    """Queue an event in the caller's transaction (published later, Block C2)."""
    await db.execute(
        insert(OutboxEvent).values(
            aggregate=aggregate, event_type=event_type, payload=payload
        )
    )
