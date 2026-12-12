"""Test doubles for application ports and infrastructure."""

from collections.abc import Sequence
from typing import Any

import redis.asyncio as redis


class RecordingCache:
    """In-memory SnapshotCache that records invalidations."""

    def __init__(self) -> None:
        self.store: dict[str, dict[str, bool]] = {}
        self.invalidated: list[list[str]] = []

    async def get(self, environment_key: str) -> dict[str, bool] | None:
        return self.store.get(environment_key)

    async def set(self, environment_key: str, snapshot: dict[str, bool]) -> None:
        self.store[environment_key] = snapshot

    async def invalidate(self, environment_keys: Sequence[str]) -> None:
        self.invalidated.append(list(environment_keys))
        for key in environment_keys:
            self.store.pop(key, None)


class UnavailableRedis:
    """Stands in for a Redis server that is down: every command raises ConnectionError."""

    def __getattr__(self, name: str) -> Any:
        async def _fail(*_args: Any, **_kwargs: Any) -> Any:
            raise redis.ConnectionError("Connection refused")

        return _fail
