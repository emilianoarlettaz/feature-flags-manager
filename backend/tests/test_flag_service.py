from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.unit_of_work import SqlUnitOfWork
from app.application.flag_service import FlagService
from app.domain.errors import (
    EnvironmentNotFound,
    FlagAlreadyExists,
    FlagNotFound,
    VersionConflict,
)
from app.domain.models import AuditEvent
from tests.fakes import RecordingCache

pytestmark = pytest.mark.usefixtures("clean_db")


@pytest.fixture
def cache() -> RecordingCache:
    return RecordingCache()


@pytest.fixture
def service(
    session_factory: async_sessionmaker[AsyncSession], cache: RecordingCache
) -> FlagService:
    return FlagService(lambda: SqlUnitOfWork(session_factory), cache)


async def _events(engine: AsyncEngine, event_type: str | None = None) -> list[Any]:
    query = "SELECT aggregate_key, event_type, payload, published_at FROM outbox_event"
    params: dict[str, str] = {}
    if event_type:
        query += " WHERE event_type = :event_type"
        params["event_type"] = event_type
    async with engine.connect() as conn:
        return list((await conn.execute(text(query + " ORDER BY created_at"), params)).all())


async def _create(service: FlagService, key: str = "new-checkout") -> None:
    await service.create_flag(key, "New checkout", "", actor="alice", request_id="req-1")


async def test_create_flag_starts_disabled_everywhere(service: FlagService) -> None:
    flag = await service.create_flag("new-checkout", "New checkout", "desc", "alice", None)
    assert set(flag.states) == {"dev", "prod"}
    assert all(not s.enabled and s.version == 1 for s in flag.states.values())
    assert flag.description == "desc"


async def test_create_flag_writes_one_created_event(
    service: FlagService, engine: AsyncEngine
) -> None:
    await _create(service)
    events = await _events(engine)
    assert len(events) == 1
    event = events[0]
    assert event.event_type == "flag.created"
    assert event.aggregate_key == "new-checkout"
    assert event.payload["actor"] == "alice"
    assert event.payload["request_id"] == "req-1"
    assert event.payload["after"]["key"] == "new-checkout"
    assert event.published_at is None


async def test_create_flag_invalidates_all_environments(
    service: FlagService, cache: RecordingCache
) -> None:
    await _create(service)
    assert [set(keys) for keys in cache.invalidated] == [{"dev", "prod"}]


async def test_create_duplicate_raises(service: FlagService, engine: AsyncEngine) -> None:
    await _create(service)
    with pytest.raises(FlagAlreadyExists):
        await _create(service)
    assert len(await _events(engine)) == 1


async def test_toggle_increments_version_and_writes_event(
    service: FlagService, engine: AsyncEngine, cache: RecordingCache
) -> None:
    await _create(service)
    cache.invalidated.clear()

    flag = await service.set_enabled("new-checkout", "dev", True, 1, "bob", "req-2")

    assert flag.states["dev"].enabled is True
    assert flag.states["dev"].version == 2
    assert flag.states["prod"].enabled is False
    events = await _events(engine, "flag.toggled")
    assert len(events) == 1
    payload = events[0].payload
    assert payload["actor"] == "bob"
    assert payload["environment"] == "dev"
    assert payload["before"] == {"enabled": False, "version": 1}
    assert payload["after"] == {"enabled": True, "version": 2}
    assert cache.invalidated == [["dev"]]


async def test_toggle_stale_version_conflicts(service: FlagService, engine: AsyncEngine) -> None:
    await _create(service)
    await service.set_enabled("new-checkout", "dev", True, 1, "bob", None)

    with pytest.raises(VersionConflict) as exc_info:
        await service.set_enabled("new-checkout", "dev", False, 1, "carol", None)

    assert exc_info.value.current.states["dev"].version == 2
    assert len(await _events(engine, "flag.toggled")) == 1


async def test_toggle_same_value_is_noop(
    service: FlagService, engine: AsyncEngine, cache: RecordingCache
) -> None:
    await _create(service)
    cache.invalidated.clear()

    flag = await service.set_enabled("new-checkout", "dev", False, 1, "bob", None)

    assert flag.states["dev"].version == 1
    assert await _events(engine, "flag.toggled") == []
    assert cache.invalidated == []


async def test_toggle_unknown_env_and_flag(service: FlagService) -> None:
    await _create(service)
    with pytest.raises(EnvironmentNotFound):
        await service.set_enabled("new-checkout", "staging", True, 1, "bob", None)
    with pytest.raises(FlagNotFound):
        await service.set_enabled("missing-flag", "dev", True, 1, "bob", None)


async def test_get_unknown_flag_raises(service: FlagService) -> None:
    with pytest.raises(FlagNotFound):
        await service.get_flag("missing-flag")


async def test_list_flags_ordered_by_key(service: FlagService) -> None:
    await _create(service, "zeta-flag")
    await _create(service, "alpha-flag")
    assert [f.key for f in await service.list_flags()] == ["alpha-flag", "zeta-flag"]


class _FailingAuditSink:
    async def record(self, event: AuditEvent) -> None:
        raise RuntimeError("audit store unavailable")


async def test_audit_failure_rolls_back_everything(
    session_factory: async_sessionmaker[AsyncSession], engine: AsyncEngine
) -> None:
    healthy = FlagService(lambda: SqlUnitOfWork(session_factory), RecordingCache())
    await _create(healthy)
    failing = FlagService(
        lambda: SqlUnitOfWork(session_factory, audit_factory=lambda _s: _FailingAuditSink()),
        RecordingCache(),
    )

    with pytest.raises(RuntimeError):
        await failing.set_enabled("new-checkout", "dev", True, 1, "bob", None)

    flag = await healthy.get_flag("new-checkout")
    assert flag.states["dev"].enabled is False
    assert flag.states["dev"].version == 1
    assert await _events(engine, "flag.toggled") == []
