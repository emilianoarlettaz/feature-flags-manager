import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.db.unit_of_work import SqlUnitOfWork
from app.application.flag_service import FlagService
from app.seed import SAMPLE_FLAGS, seed
from tests.fakes import RecordingCache

pytestmark = pytest.mark.usefixtures("clean_db")


async def test_seed_is_idempotent(session_factory: async_sessionmaker[AsyncSession]) -> None:
    service = FlagService(lambda: SqlUnitOfWork(session_factory), RecordingCache())

    assert await seed(service) == 4
    assert await seed(service) == 0

    keys = [f.key for f in await service.list_flags()]
    assert keys == sorted(["new-checkout", "dark-mode", "ai-search-assistant", "beta-dashboard"])
    assert len(SAMPLE_FLAGS) == 4


async def test_seed_entrypoint_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import seed as seed_module
    from app.config import get_settings
    from tests.conftest import TEST_DATABASE_URL

    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    try:
        await seed_module._main()
    finally:
        get_settings.cache_clear()
