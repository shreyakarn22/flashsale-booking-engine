"""Old idempotency keys are deleted; young ones stay."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.workers.cleanup import delete_old_keys
from tests.conftest import CommittedShow

DAY = 86_400


async def test_only_keys_older_than_the_ttl_are_deleted(
    committed_show: CommittedShow,
):
    ages = {"young": 60, "almost": DAY - 60, "old": DAY + 60, "ancient": 30 * DAY}
    async with committed_show.engine.begin() as c:
        for key, age in ages.items():
            await c.execute(
                text(
                    "INSERT INTO idempotency_keys "
                    "(user_id, key, request_hash, response_body, created_at) "
                    "VALUES ('u1', :k, 'h', '{}', now() - make_interval(secs => :a))"
                ),
                {"k": key, "a": age},
            )
    sessions = async_sessionmaker(committed_show.engine, expire_on_commit=False)

    assert await delete_old_keys(sessions, ttl_seconds=DAY) == 2

    async with committed_show.engine.connect() as c:
        left = (await c.execute(text("SELECT key FROM idempotency_keys"))).scalars()
        assert sorted(left) == ["almost", "young"]
