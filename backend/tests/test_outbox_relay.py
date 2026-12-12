import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.audit.outbox_relay import OutboxRelay
from app.adapters.db.unit_of_work import SqlUnitOfWork
from app.application.flag_service import FlagService
from tests.fakes import RecordingCache

pytestmark = pytest.mark.usefixtures("clean_db")


async def _create_flags(session_factory: async_sessionmaker[AsyncSession], *keys: str) -> None:
    service = FlagService(lambda: SqlUnitOfWork(session_factory), RecordingCache())
    for key in keys:
        await service.create_flag(key, key, "", "alice", None)


async def _pending(engine: AsyncEngine) -> int:
    async with engine.connect() as conn:
        result = await conn.execute(
            text("SELECT count(*) FROM outbox_event WHERE published_at IS NULL")
        )
        return int(result.scalar_one())


async def test_relay_marks_pending_published(
    session_factory: async_sessionmaker[AsyncSession], engine: AsyncEngine
) -> None:
    await _create_flags(session_factory, "flag-one", "flag-two")
    relay = OutboxRelay(session_factory, interval_seconds=0.01)

    assert await relay.relay_once() == 2
    assert await _pending(engine) == 0
    assert await relay.relay_once() == 0


async def test_relay_respects_batch_size(
    session_factory: async_sessionmaker[AsyncSession], engine: AsyncEngine
) -> None:
    await _create_flags(session_factory, "flag-one", "flag-two")
    relay = OutboxRelay(session_factory, interval_seconds=0.01, batch_size=1)

    assert await relay.relay_once() == 1
    assert await _pending(engine) == 1
