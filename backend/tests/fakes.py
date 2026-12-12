"""Test doubles for application ports and infrastructure."""

from collections.abc import Sequence
from typing import Any

import redis.asyncio as redis


class RecordingCache:
    """In-memory SnapshotCache that records invalidations."""

    def __init__(self) -> None:
        self.store: dict[str, dict[str, bool]] = {}
        self.generations: dict[str, int] = {}
        self.invalidated: list[list[str]] = []

    async def get(self, environment_key: str) -> dict[str, bool] | None:
        return self.store.get(environment_key)

    async def generation(self, environment_key: str) -> str:
        return str(self.generations.get(environment_key, 0))

    async def set_if_current(
        self, environment_key: str, snapshot: dict[str, bool], generation: str
    ) -> None:
        if await self.generation(environment_key) == generation:
            self.store[environment_key] = snapshot

    async def invalidate(self, environment_keys: Sequence[str]) -> None:
        self.invalidated.append(list(environment_keys))
        for key in environment_keys:
            self.generations[key] = self.generations.get(key, 0) + 1
            self.store.pop(key, None)


class UnavailableRedis:
    """Stands in for a Redis server that is down: every command raises ConnectionError."""

    def __getattr__(self, name: str) -> Any:
        async def _fail(*_args: Any, **_kwargs: Any) -> Any:
            raise redis.ConnectionError("Connection refused")

        if name == "pipeline":
            return _FailingPipelineFactory()
        return _fail


class _FailingPipelineFactory:
    def __call__(self, *_args: Any, **_kwargs: Any) -> "_FailingPipelineFactory":
        return self

    async def __aenter__(self) -> Any:
        raise redis.ConnectionError("Connection refused")

    async def __aexit__(self, *_exc: object) -> None:
        return None
