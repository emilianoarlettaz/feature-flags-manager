from collections.abc import Sequence


class NullSnapshotCache:
    """No-op cache: every read is a miss. Used until a real cache adapter is wired."""

    async def get(self, environment_key: str) -> dict[str, bool] | None:
        return None

    async def set(self, environment_key: str, snapshot: dict[str, bool]) -> None:
        return None

    async def invalidate(self, environment_keys: Sequence[str]) -> None:
        return None
