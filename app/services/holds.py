"""Create and release seat holds. Redis decides who holds a seat."""

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import (
    HoldLimitExceeded,
    NotAdmitted,
    SeatAlreadyBooked,
    SeatHeld,
    SeatNotFound,
)
from app.repositories import holds as repo
from app.repositories import shows as shows_repo
from app.repositories.seats import seat_states
from app.services import seat_events, waiting_room
from app.services.idempotent_booking import IdempotencyKeyReused


@dataclass(frozen=True)
class Hold:
    token: str
    expires_at: datetime
    seat_ids: list[int]


def _hash(show_id: int, seat_ids: list[int], user_id: str) -> str:
    canonical = json.dumps(
        {"show_id": show_id, "seat_ids": seat_ids, "user_id": user_id},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


async def create_hold(
    db: AsyncSession,
    redis: Redis,
    settings: Settings,
    *,
    show_id: int,
    seat_ids: list[int],
    user_id: str,
    idempotency_key: str,
) -> Hold:
    """Hold every seat for the user, or none.

    Raises NotAdmitted, SeatNotFound, SeatAlreadyBooked (Postgres), SeatHeld,
    HoldLimitExceeded or IdempotencyKeyReused. A seat booked between the
    Postgres check and the Redis script can still get a hold; booking it then
    fails on the unique constraint.
    """
    ids = sorted(seat_ids)
    # The waiting room is required by the global setting OR by the show's own
    # switch. The show is only looked up when the setting is off.
    required = settings.waiting_room_required or await shows_repo.waiting_room_enabled(
        db, show_id
    )
    if required and not await waiting_room.is_admitted(redis, show_id, user_id):
        raise NotAdmitted(user_id)

    states = await seat_states(db, show_id, ids)
    if states.missing:
        raise SeatNotFound(states.missing)
    if states.booked:
        raise SeatAlreadyBooked(states.booked)

    attempt = await repo.create_hold(
        redis,
        token=secrets.token_urlsafe(24),
        show_id=show_id,
        seat_ids=ids,
        user_id=user_id,
        idempotency_key=idempotency_key,
        request_hash=_hash(show_id, ids, user_id),
        ttl_ms=round(settings.hold_ttl_seconds * 1000),
        limit=settings.max_held_seats_per_user,
    )
    if attempt.status == "key_reused":
        raise IdempotencyKeyReused(idempotency_key)
    if attempt.status == "conflict":
        raise SeatHeld(attempt.seat_ids)
    if attempt.status == "limit":
        raise HoldLimitExceeded(user_id)
    assert attempt.token is not None and attempt.expires_ms is not None
    if attempt.status == "created":  # a replay changed nothing
        await seat_events.announce_held(redis, show_id, ids, attempt.expires_ms)
    return Hold(
        token=attempt.token,
        expires_at=datetime.fromtimestamp(attempt.expires_ms / 1000, UTC),
        seat_ids=ids,
    )
