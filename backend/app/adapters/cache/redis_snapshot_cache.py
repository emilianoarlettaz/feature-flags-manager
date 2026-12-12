import json
import logging
from collections.abc import Sequence

import redis.asyncio as redis

logger = logging.getLogger(__name__)

KEY_PREFIX = "flags:snapshot:"


class RedisSnapshotCache:
    """Shared snapshot cache in Redis.

    Fails open: any Redis error is logged and treated as a cache miss (or a no-op write), so the
    evaluation path keeps working from Postgres when Redis is down. The TTL is a safety net;
    correctness comes from explicit invalidation after each committed write.
    """

    def __init__(self, client: redis.Redis, ttl_seconds: int) -> None:
        self._client = client
        self._ttl = ttl_seconds

    async def get(self, environment_key: str) -> dict[str, bool] | None:
        try:
            raw = await self._client.get(KEY_PREFIX + environment_key)
        except redis.RedisError:
            logger.warning("cache_unavailable", extra={"operation": "get"}, exc_info=True)
            return None
        if raw is None:
            logger.info("cache_miss", extra={"environment": environment_key})
            return None
        logger.info("cache_hit", extra={"environment": environment_key})
        snapshot: dict[str, bool] = json.loads(raw)
        return snapshot

    async def set(self, environment_key: str, snapshot: dict[str, bool]) -> None:
        try:
            await self._client.set(KEY_PREFIX + environment_key, json.dumps(snapshot), ex=self._ttl)
        except redis.RedisError:
            logger.warning("cache_unavailable", extra={"operation": "set"}, exc_info=True)

    async def invalidate(self, environment_keys: Sequence[str]) -> None:
        if not environment_keys:
            return
        try:
            await self._client.delete(*(KEY_PREFIX + key for key in environment_keys))
        except redis.RedisError:
            # Worst case the stale snapshot lives until its TTL expires.
            logger.warning("cache_unavailable", extra={"operation": "invalidate"}, exc_info=True)
