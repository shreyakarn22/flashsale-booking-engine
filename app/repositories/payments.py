"""SQL for holds rows, payments and payment attempts. No rules here.

Lock order, everywhere: hold row, then payment row, then seats. Two
transactions that take locks in the same order cannot deadlock.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, Hold, Payment, PaymentAttempt, Seat


@dataclass(frozen=True)
class HoldRow:
    id: uuid.UUID
    show_id: int
    seat_ids: list[int]
    user_id: str
    token: str
    expires_at: datetime


@dataclass(frozen=True)
class PaymentRow:
    id: uuid.UUID
    hold_id: uuid.UUID
    amount_paise: int
    status: str
    idempotency_key: str


@dataclass(frozen=True)
class AttemptRow:
    id: uuid.UUID
    payment_id: uuid.UUID
    status: str
    created_at: datetime
    finished_at: datetime | None


_HOLD = (
    Hold.id,
    Hold.show_id,
    Hold.seat_ids,
    Hold.user_id,
    Hold.token,
    Hold.expires_at,
)
_PAYMENT = (
    Payment.id,
    Payment.hold_id,
    Payment.amount_paise,
    Payment.status,
    Payment.idempotency_key,
)
_ATTEMPT = (
    PaymentAttempt.id,
    PaymentAttempt.payment_id,
    PaymentAttempt.status,
    PaymentAttempt.created_at,
    PaymentAttempt.finished_at,
)


async def _one(db: AsyncSession, row_type, stmt):
    row = (await db.execute(stmt)).first()
    return row_type(*row) if row else None


# --- holds -------------------------------------------------------------------


async def add_hold(
    db: AsyncSession,
    *,
    token: str,
    show_id: int,
    seat_ids: list[int],
    user_id: str,
    expires_at: datetime,
) -> None:
    """Record a Redis hold in Postgres, once. Payments reference this row."""
    await db.execute(
        insert(Hold)
        .values(
            token=token,
            show_id=show_id,
            seat_ids=seat_ids,
            user_id=user_id,
            expires_at=expires_at,
        )
        .on_conflict_do_nothing(index_elements=["token"])
    )


async def find_hold(db: AsyncSession, token: str) -> HoldRow | None:
    return await _one(db, HoldRow, select(*_HOLD).where(Hold.token == token))


async def get_hold(db: AsyncSession, hold_id: uuid.UUID) -> HoldRow | None:
    return await _one(db, HoldRow, select(*_HOLD).where(Hold.id == hold_id))


async def lock_hold(db: AsyncSession, hold_id: uuid.UUID) -> HoldRow | None:
    stmt = select(*_HOLD).where(Hold.id == hold_id).with_for_update()
    return await _one(db, HoldRow, stmt)


async def consume_hold(db: AsyncSession, hold_id: uuid.UUID) -> None:
    await db.execute(update(Hold).where(Hold.id == hold_id).values(status="consumed"))


# --- payments ----------------------------------------------------------------


async def find_payment(db: AsyncSession, payment_id: uuid.UUID) -> PaymentRow | None:
    stmt = select(*_PAYMENT).where(Payment.id == payment_id)
    return await _one(db, PaymentRow, stmt)


async def find_payment_by_key(db: AsyncSession, key: str) -> PaymentRow | None:
    stmt = select(*_PAYMENT).where(Payment.idempotency_key == key)
    return await _one(db, PaymentRow, stmt)


async def lock_payment(db: AsyncSession, payment_id: uuid.UUID) -> PaymentRow | None:
    stmt = select(*_PAYMENT).where(Payment.id == payment_id).with_for_update()
    return await _one(db, PaymentRow, stmt)


async def lock_payment_of_hold(
    db: AsyncSession, hold_id: uuid.UUID
) -> PaymentRow | None:
    stmt = select(*_PAYMENT).where(Payment.hold_id == hold_id).with_for_update()
    return await _one(db, PaymentRow, stmt)


async def insert_payment(
    db: AsyncSession, *, hold_id: uuid.UUID, amount_paise: int, key: str
) -> uuid.UUID | None:
    """A new pending payment, or None if the key is already taken."""
    stmt = (
        insert(Payment)
        .values(
            hold_id=hold_id,
            amount_paise=amount_paise,
            idempotency_key=key,
            status="pending",
        )
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
        .returning(Payment.id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def set_payment_status(
    db: AsyncSession, payment_id: uuid.UUID, status: str
) -> None:
    await db.execute(
        update(Payment).where(Payment.id == payment_id).values(status=status)
    )


async def seat_prices(db: AsyncSession, show_id: int, seat_ids: list[int]) -> list[int]:
    stmt = select(Seat.price_paise).where(
        Seat.show_id == show_id, Seat.id.in_(seat_ids)
    )
    return list((await db.execute(stmt)).scalars())


async def first_booking_id(db: AsyncSession, payment_id: uuid.UUID) -> uuid.UUID | None:
    """The order's id: the booking of its lowest seat id."""
    stmt = (
        select(Booking.id)
        .where(Booking.payment_id == payment_id)
        .order_by(Booking.seat_id)
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


# --- attempts ----------------------------------------------------------------


async def insert_attempt(db: AsyncSession, payment_id: uuid.UUID) -> uuid.UUID:
    stmt = (
        insert(PaymentAttempt)
        .values(payment_id=payment_id)
        .returning(PaymentAttempt.id)
    )
    return (await db.execute(stmt)).scalar_one()


async def find_attempt(db: AsyncSession, attempt_id: uuid.UUID) -> AttemptRow | None:
    stmt = select(*_ATTEMPT).where(PaymentAttempt.id == attempt_id)
    return await _one(db, AttemptRow, stmt)


async def list_attempts(db: AsyncSession, payment_id: uuid.UUID) -> list[AttemptRow]:
    stmt = (
        select(*_ATTEMPT)
        .where(PaymentAttempt.payment_id == payment_id)
        .order_by(PaymentAttempt.created_at, PaymentAttempt.id)
    )
    return [AttemptRow(*row) for row in await db.execute(stmt)]


async def stale_attempts(
    db: AsyncSession, older_than_seconds: float, limit: int
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """(attempt id, payment id) of attempts pending for too long, oldest first."""
    cutoff = func.clock_timestamp() - timedelta(seconds=older_than_seconds)
    stmt = (
        select(PaymentAttempt.id, PaymentAttempt.payment_id)
        .where(PaymentAttempt.status == "pending", PaymentAttempt.created_at < cutoff)
        .order_by(PaymentAttempt.created_at)
        .limit(limit)
    )
    return [(row.id, row.payment_id) for row in await db.execute(stmt)]


async def finish_attempt(db: AsyncSession, attempt_id: uuid.UUID, status: str) -> None:
    await db.execute(
        update(PaymentAttempt)
        .where(PaymentAttempt.id == attempt_id)
        .values(status=status, finished_at=func.clock_timestamp())
    )
