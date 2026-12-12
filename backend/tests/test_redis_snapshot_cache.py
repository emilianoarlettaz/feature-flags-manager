import fakeredis
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.cache.redis_snapshot_cache import RedisSnapshotCache
from app.adapters.db.unit_of_work import SqlUnitOfWork
from app.application.evaluation_service import EvaluationService
from app.application.flag_service import FlagService


@pytest.fixture
def cache() -> RedisSnapshotCache:
    return RedisSnapshotCache(fakeredis.FakeAsyncRedis(), ttl_seconds=60)


async def test_snapshot_stored_when_generation_unchanged(cache: RedisSnapshotCache) -> None:
    generation = await cache.generation("dev")
    await cache.set_if_current("dev", {"new-checkout": True}, generation)
    assert await cache.get("dev") == {"new-checkout": True}


async def test_stale_snapshot_discarded_after_invalidation(cache: RedisSnapshotCache) -> None:
    # A reader captured the generation, then a write committed and invalidated the cache
    # while the reader was still loading from Postgres: its snapshot is stale.
    generation = await cache.generation("dev")
    await cache.invalidate(["dev"])

    await cache.set_if_current("dev", {"new-checkout": False}, generation)

    assert await cache.get("dev") is None


class _WriteDuringReadCache(RedisSnapshotCache):
    """Simulates a flag write that commits and invalidates while a reader queries Postgres."""

    async def generation(self, environment_key: str) -> str:
        token = await super().generation(environment_key)
        await self.invalidate([environment_key])
        return token


@pytest.mark.usefixtures("clean_db")
async def test_evaluation_does_not_cache_snapshot_raced_by_a_write(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    cache = _WriteDuringReadCache(fakeredis.FakeAsyncRedis(), ttl_seconds=60)
    uow_factory = lambda: SqlUnitOfWork(session_factory)  # noqa: E731
    await FlagService(uow_factory, cache).create_flag("kill-switch", "Kill", "", "a", None)

    snapshot = await EvaluationService(uow_factory, cache).snapshot("prod")

    assert snapshot == {"kill-switch": False}
    assert await cache.get("prod") is None
