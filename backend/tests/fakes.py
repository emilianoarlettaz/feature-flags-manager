"""Test doubles for application ports."""

from collections.abc import Sequence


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
