"""Ports: the interfaces the application core needs. Adapters implement them."""

from collections.abc import Callable, Sequence
from types import TracebackType
from typing import Protocol, Self

from app.domain.models import AuditEvent, Environment, Flag


class FlagRepository(Protocol):
    async def list_all(self) -> list[Flag]: ...

    async def get(self, key: str) -> Flag | None: ...

    async def add(self, key: str, name: str, description: str) -> Flag:
        """Insert a flag plus a disabled state for every environment. Raises FlagAlreadyExists."""
        ...

    async def set_enabled(
        self, key: str, environment_key: str, enabled: bool, expected_version: int
    ) -> bool:
        """Optimistic update. Returns False when `expected_version` no longer matches."""
        ...


class EnvironmentRepository(Protocol):
    async def list_all(self) -> list[Environment]: ...

    async def get(self, key: str) -> Environment | None: ...


class AuditSink(Protocol):
    async def record(self, event: AuditEvent) -> None: ...


class UnitOfWork(Protocol):
    """One database transaction. Rolls back on exit unless `commit()` was called."""

    @property
    def flags(self) -> FlagRepository: ...

    @property
    def environments(self) -> EnvironmentRepository: ...

    @property
    def audit(self) -> AuditSink: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...


UnitOfWorkFactory = Callable[[], UnitOfWork]


class SnapshotCache(Protocol):
    """Per-environment `{flag_key: enabled}` snapshot cache. Implementations must fail open."""

    async def get(self, environment_key: str) -> dict[str, bool] | None: ...

    async def set(self, environment_key: str, snapshot: dict[str, bool]) -> None: ...

    async def invalidate(self, environment_keys: Sequence[str]) -> None: ...
