from collections.abc import Callable
from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.audit.outbox_audit_sink import OutboxAuditSink
from app.adapters.db.repositories import SqlEnvironmentRepository, SqlFlagRepository
from app.application.ports import AuditSink


class SqlUnitOfWork:
    """A single SQLAlchemy session/transaction shared by repositories and the audit sink."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        audit_factory: Callable[[AsyncSession], AuditSink] = OutboxAuditSink,
    ) -> None:
        self._session_factory = session_factory
        self._audit_factory = audit_factory

    async def __aenter__(self) -> Self:
        self._session = self._session_factory()
        self._committed = False
        self.flags = SqlFlagRepository(self._session)
        self.environments = SqlEnvironmentRepository(self._session)
        self.audit = self._audit_factory(self._session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if not self._committed:
                await self._session.rollback()
        finally:
            await self._session.close()

    async def commit(self) -> None:
        await self._session.commit()
        self._committed = True
