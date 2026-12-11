"""book_seats: all-or-nothing booking, for both locking strategies.

These tests use one request at a time. The concurrent cases are in
test_booking_concurrency.py.
"""

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import BookingError, SeatAlreadyBooked, SeatNotFound
from app.repositories import bookings as repo
from app.services import booking as booking_service
from app.services.booking import book_seats
from tests.conftest import CommittedShow

STRATEGIES = ["pessimistic", "optimistic"]


async def book_and_commit(
    world: CommittedShow, seat_ids: list[int], user: str, strategy: str
):
    async with AsyncSession(world.engine) as session:
        rows = await book_seats(
            session,
            show_id=world.show_id,
            seat_ids=seat_ids,
            user_id=user,
            strategy=strategy,
        )
        await session.commit()
    return rows


async def booked_seat_ids(session: AsyncSession, show_id: int) -> list[int]:
    result = await session.execute(
        text("SELECT seat_id FROM bookings WHERE show_id = :s ORDER BY seat_id"),
        {"s": show_id},
    )
    return list(result.scalars())


async def versions(session: AsyncSession, seat_ids: list[int]) -> list[int]:
    result = await session.execute(
        text("SELECT version FROM seats WHERE id = ANY(:ids) ORDER BY id"),
        {"ids": seat_ids},
    )
    return list(result.scalars())


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_books_every_requested_seat(committed_show: CommittedShow, strategy):
    w = committed_show
    wanted = w.seat_ids[:3]

    rows = await book_and_commit(w, wanted, "alice", strategy)

    assert [r.seat_id for r in rows] == wanted
    async with AsyncSession(w.engine) as s:
        assert await booked_seat_ids(s, w.show_id) == wanted
        owners = await s.execute(text("SELECT DISTINCT user_id FROM bookings"))
        assert list(owners.scalars()) == ["alice"]


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_service_does_not_commit(committed_show: CommittedShow, strategy):
    w = committed_show
    async with AsyncSession(w.engine) as caller:
        await book_seats(
            caller,
            show_id=w.show_id,
            seat_ids=w.seat_ids[:2],
            user_id="alice",
            strategy=strategy,
        )
        # The caller has not committed, so a second connection sees nothing.
        async with AsyncSession(w.engine) as other:
            assert await booked_seat_ids(other, w.show_id) == []
        await caller.rollback()
        assert await booked_seat_ids(caller, w.show_id) == []


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_unsorted_and_duplicate_ids_are_accepted(
    committed_show: CommittedShow, strategy
):
    w = committed_show
    a, b, c = w.seat_ids[:3]

    rows = await book_and_commit(w, [c, a, a, b], "alice", strategy)

    assert [r.seat_id for r in rows] == [a, b, c]


async def test_empty_request_is_rejected(committed_show: CommittedShow):
    async with AsyncSession(committed_show.engine) as s:
        with pytest.raises(ValueError):
            await book_seats(
                s,
                show_id=committed_show.show_id,
                seat_ids=[],
                user_id="alice",
                strategy="pessimistic",
            )


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_one_taken_seat_books_none_of_the_seats(
    committed_show: CommittedShow, strategy
):
    w = committed_show
    s1, s2, s3 = w.seat_ids[:3]
    await book_and_commit(w, [s2], "alice", strategy)

    async with AsyncSession(w.engine) as s:
        with pytest.raises(SeatAlreadyBooked) as err:
            await book_seats(
                s,
                show_id=w.show_id,
                seat_ids=[s1, s2, s3],
                user_id="bob",
                strategy=strategy,
            )
        assert err.value.seat_ids == (s2,)
        # No rollback by the caller: the service itself must have left nothing
        # behind, and the transaction must still be usable.
        assert await booked_seat_ids(s, w.show_id) == [s2]
        assert await versions(s, [s1, s3]) == [0, 0]


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_a_seat_of_another_show_is_not_found(
    committed_show: CommittedShow, strategy
):
    w = committed_show
    async with AsyncSession(w.engine) as s:
        with pytest.raises(SeatNotFound) as err:
            await book_seats(
                s,
                show_id=w.show_id,
                seat_ids=[w.seat_ids[0], w.other_show_seat_id],
                user_id="alice",
                strategy=strategy,
            )
        assert err.value.seat_ids == (w.other_show_seat_id,)
        assert await booked_seat_ids(s, w.show_id) == []


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_a_seat_id_that_does_not_exist_is_not_found(
    committed_show: CommittedShow, strategy
):
    async with AsyncSession(committed_show.engine) as s:
        with pytest.raises(SeatNotFound):
            await book_seats(
                s,
                show_id=committed_show.show_id,
                seat_ids=[999_999_999],
                user_id="alice",
                strategy=strategy,
            )


def test_domain_errors_share_a_base_class():
    assert issubclass(SeatAlreadyBooked, BookingError)
    assert issubclass(SeatNotFound, BookingError)


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_unique_constraint_is_the_final_guard(
    committed_show: CommittedShow, monkeypatch, strategy
):
    """Simulate the race: the 'already booked?' check misses a committed row."""
    w = committed_show
    s1, s2, s3 = w.seat_ids[:3]
    await book_and_commit(w, [s2], "alice", strategy)

    async def check_sees_nothing(*args, **kwargs):
        return []

    monkeypatch.setattr(repo, "find_booked_seat_ids", check_sees_nothing)

    async with AsyncSession(w.engine) as s:
        with pytest.raises(SeatAlreadyBooked) as err:
            await book_seats(
                s,
                show_id=w.show_id,
                seat_ids=[s1, s2, s3],
                user_id="bob",
                strategy=strategy,
            )
        assert s2 in err.value.seat_ids
        # The savepoint undid the earlier writes of this request.
        assert await booked_seat_ids(s, w.show_id) == [s2]
        assert await versions(s, [s1, s3]) == [0, 0]


@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_other_integrity_errors_are_not_hidden(
    committed_show: CommittedShow, monkeypatch, strategy
):
    w = committed_show

    async def insert_with_bad_status(db, show_id, seat_ids, user_id):
        await db.execute(
            text(
                "INSERT INTO bookings (show_id, seat_id, user_id, status) "
                "VALUES (:s, :seat, 'x', 'bogus')"
            ),
            {"s": show_id, "seat": seat_ids[0]},
        )

    monkeypatch.setattr(repo, "insert_bookings", insert_with_bad_status)

    async with AsyncSession(w.engine) as s:
        with pytest.raises(IntegrityError, match="status_allowed"):
            await book_seats(
                s,
                show_id=w.show_id,
                seat_ids=[w.seat_ids[0]],
                user_id="alice",
                strategy=strategy,
            )


async def test_optimistic_bumps_the_version(committed_show: CommittedShow):
    w = committed_show
    wanted = w.seat_ids[:2]

    await book_and_commit(w, wanted, "alice", "optimistic")

    async with AsyncSession(w.engine) as s:
        assert await versions(s, wanted) == [1, 1]
        assert await versions(s, w.seat_ids[2:4]) == [0, 0]


async def test_pessimistic_leaves_the_version_alone(committed_show: CommittedShow):
    w = committed_show
    wanted = w.seat_ids[:2]

    await book_and_commit(w, wanted, "alice", "pessimistic")

    async with AsyncSession(w.engine) as s:
        assert await versions(s, wanted) == [0, 0]


async def test_optimistic_stale_version_means_seat_already_booked(
    committed_show: CommittedShow, monkeypatch
):
    """The version changed between our read and our UPDATE: that is a conflict."""
    w = committed_show
    real_read = repo.read_seat_versions

    async def stale_read(*args, **kwargs):
        return {
            seat_id: v - 1 for seat_id, v in (await real_read(*args, **kwargs)).items()
        }

    monkeypatch.setattr(repo, "read_seat_versions", stale_read)

    async with AsyncSession(w.engine) as s:
        with pytest.raises(SeatAlreadyBooked) as err:
            await book_seats(
                s,
                show_id=w.show_id,
                seat_ids=w.seat_ids[:2],
                user_id="alice",
                strategy="optimistic",
            )
        assert set(err.value.seat_ids) <= set(w.seat_ids[:2])
        assert await booked_seat_ids(s, w.show_id) == []
        assert await versions(s, w.seat_ids[:2]) == [0, 0]


async def test_optimistic_reads_versions_before_checking_bookings(
    committed_show: CommittedShow, monkeypatch
):
    """The version we compare against must not be newer than the bookings check."""
    w = committed_show
    calls: list[str] = []
    real_read, real_find = repo.read_seat_versions, repo.find_booked_seat_ids

    async def spy_read(*args, **kwargs):
        calls.append("versions")
        return await real_read(*args, **kwargs)

    async def spy_find(*args, **kwargs):
        calls.append("bookings")
        return await real_find(*args, **kwargs)

    monkeypatch.setattr(repo, "read_seat_versions", spy_read)
    monkeypatch.setattr(repo, "find_booked_seat_ids", spy_find)

    await book_and_commit(w, w.seat_ids[:2], "alice", "optimistic")

    assert calls == ["versions", "bookings"]


def make_settings(**overrides) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@127.0.0.1:5432/test",
        redis_url="redis://127.0.0.1:6379/0",
        **overrides,
    )


def test_strategy_setting_defaults_to_pessimistic():
    assert make_settings().booking_lock_strategy == "pessimistic"


def test_strategy_setting_reads_the_environment(monkeypatch):
    monkeypatch.setenv("BOOKING_LOCK_STRATEGY", "optimistic")

    assert make_settings().booking_lock_strategy == "optimistic"


def test_strategy_setting_rejects_unknown_values():
    with pytest.raises(ValidationError):
        make_settings(booking_lock_strategy="yolo")


async def test_no_strategy_argument_uses_the_setting(
    committed_show: CommittedShow, monkeypatch
):
    w = committed_show
    monkeypatch.setattr(
        booking_service,
        "get_settings",
        lambda: make_settings(booking_lock_strategy="optimistic"),
    )

    async with AsyncSession(w.engine) as s:
        await book_seats(s, show_id=w.show_id, seat_ids=w.seat_ids[:1], user_id="alice")
        await s.commit()
        assert await versions(s, w.seat_ids[:1]) == [1]  # optimistic ran


async def test_per_call_strategy_beats_the_setting(
    committed_show: CommittedShow, monkeypatch
):
    w = committed_show
    monkeypatch.setattr(
        booking_service,
        "get_settings",
        lambda: make_settings(booking_lock_strategy="optimistic"),
    )

    await book_and_commit(w, w.seat_ids[:1], "alice", "pessimistic")

    async with AsyncSession(w.engine) as s:
        assert await versions(s, w.seat_ids[:1]) == [0]  # pessimistic ran
