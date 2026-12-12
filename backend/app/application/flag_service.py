"""Flag management use cases."""

import logging

from app.application.ports import SnapshotCache, UnitOfWorkFactory
from app.domain.errors import EnvironmentNotFound, FlagNotFound, VersionConflict
from app.domain.models import AuditEvent, Environment, Flag

logger = logging.getLogger(__name__)


class FlagService:
    def __init__(self, uow_factory: UnitOfWorkFactory, cache: SnapshotCache) -> None:
        self._uow_factory = uow_factory
        self._cache = cache

    async def list_environments(self) -> list[Environment]:
        async with self._uow_factory() as uow:
            return await uow.environments.list_all()

    async def list_flags(self) -> list[Flag]:
        async with self._uow_factory() as uow:
            return await uow.flags.list_all()

    async def get_flag(self, key: str) -> Flag:
        async with self._uow_factory() as uow:
            flag = await uow.flags.get(key)
        if flag is None:
            raise FlagNotFound(key)
        return flag

    async def create_flag(
        self, key: str, name: str, description: str, actor: str, request_id: str | None
    ) -> Flag:
        async with self._uow_factory() as uow:
            flag = await uow.flags.add(key, name, description)
            await uow.audit.record(
                AuditEvent(
                    event_type="flag.created",
                    aggregate_key=key,
                    payload={
                        "actor": actor,
                        "environment": None,
                        "before": None,
                        "after": {"key": key, "name": name, "description": description},
                        "request_id": request_id,
                    },
                )
            )
            await uow.commit()

        # Cache invalidation happens after commit, so a rolled-back write is never cached.
        await self._cache.invalidate(list(flag.states))
        logger.info("flag_created", extra={"flag_key": key, "actor": actor})
        return flag

    async def set_enabled(
        self,
        key: str,
        environment_key: str,
        enabled: bool,
        expected_version: int,
        actor: str,
        request_id: str | None,
    ) -> Flag:
        async with self._uow_factory() as uow:
            if await uow.environments.get(environment_key) is None:
                raise EnvironmentNotFound(environment_key)
            flag = await uow.flags.get(key)
            if flag is None:
                raise FlagNotFound(key)

            state = flag.states[environment_key]
            if state.version != expected_version:
                raise VersionConflict(flag, environment_key)
            if state.enabled == enabled:
                return flag  # Idempotent: nothing changed, so no version bump and no event.

            if not await uow.flags.set_enabled(key, environment_key, enabled, expected_version):
                # Lost a race with a concurrent writer between our read and our update.
                current = await uow.flags.get(key)
                raise VersionConflict(current or flag, environment_key)

            await uow.audit.record(
                AuditEvent(
                    event_type="flag.toggled",
                    aggregate_key=key,
                    payload={
                        "actor": actor,
                        "environment": environment_key,
                        "before": {"enabled": state.enabled, "version": state.version},
                        "after": {"enabled": enabled, "version": state.version + 1},
                        "request_id": request_id,
                    },
                )
            )
            updated = await uow.flags.get(key)
            await uow.commit()

        await self._cache.invalidate([environment_key])
        logger.info(
            "flag_toggled",
            extra={
                "flag_key": key,
                "environment": environment_key,
                "enabled": enabled,
                "actor": actor,
            },
        )
        assert updated is not None  # noqa: S101 - we hold the row inside the same transaction
        return updated
