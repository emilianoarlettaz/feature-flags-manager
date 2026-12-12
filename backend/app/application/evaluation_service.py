"""Read path for SDKs/services: per-environment snapshots served from cache when possible."""

from app.application.ports import SnapshotCache, UnitOfWorkFactory
from app.domain.errors import EnvironmentNotFound, FlagNotFound


class EvaluationService:
    def __init__(self, uow_factory: UnitOfWorkFactory, cache: SnapshotCache) -> None:
        self._uow_factory = uow_factory
        self._cache = cache

    async def snapshot(self, environment_key: str) -> dict[str, bool]:
        """Return `{flag_key: enabled}` for every flag in the environment (read-through cache)."""
        cached = await self._cache.get(environment_key)
        if cached is not None:
            return cached

        generation = await self._cache.generation(environment_key)
        async with self._uow_factory() as uow:
            if await uow.environments.get(environment_key) is None:
                raise EnvironmentNotFound(environment_key)
            flags = await uow.flags.list_all()

        snapshot = {f.key: f.states[environment_key].enabled for f in flags}
        await self._cache.set_if_current(environment_key, snapshot, generation)
        return snapshot

    async def evaluate(self, environment_key: str, flag_key: str) -> bool:
        snapshot = await self.snapshot(environment_key)
        if flag_key not in snapshot:
            raise FlagNotFound(flag_key)
        return snapshot[flag_key]
