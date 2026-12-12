import json
import logging
from collections.abc import Sequence

import redis.asyncio as redis

logger = logging.getLogger(__name__)

SNAPSHOT_PREFIX = "flags:snapshot:"
GENERATION_PREFIX = "flags:generation:"


class RedisSnapshotCache:
    """Shared snapshot cache in Redis.

    Fails open: any Redis error is logged and treated as a cache miss (or a no-op write), so the
    evaluation path keeps working from Postgres when Redis is down. The TTL is a safety net;
    correctness comes from explicit invalidation after each committed write, plus a generation
    counter that stops a slow reader from caching a snapshot older than that invalidation.
    """

    def __init__(self, client: redis.Redis, ttl_seconds: int) -> None:
        self._client = client
        self._ttl = ttl_seconds

    async def get(self, environment_key: str) -> dict[str, bool] | None:
        try:
            raw = await self._client.get(SNAPSHOT_PREFIX + environment_key)
        except redis.RedisError:
            logger.warning("cache_unavailable", extra={"operation": "get"}, exc_info=True)
            return None
        if raw is None:
            logger.info("cache_miss", extra={"environment": environment_key})
            return None
        logger.info("cache_hit", extra={"environment": environment_key})
        snapshot: dict[str, bool] = json.loads(raw)
        return snapshot

    async def generation(self, environment_key: str) -> str:
        try:
            raw = await self._client.get(GENERATION_PREFIX + environment_key)
        except redis.RedisError:
            logger.warning("cache_unavailable", extra={"operation": "generation"}, exc_info=True)
            return ""
        return raw.decode() if isinstance(raw, bytes) else str(raw or "0")

    async def set_if_current(
        self, environment_key: str, snapshot: dict[str, bool], generation: str
    ) -> None:
        generation_key = GENERATION_PREFIX + environment_key
        try:
            async with self._client.pipeline(transaction=True) as pipe:
                # WATCH makes the SET fail if an invalidation bumps the generation meanwhile.
                await pipe.watch(generation_key)
                current = await pipe.get(generation_key)
                current_str = current.decode() if isinstance(current, bytes) else "0"
                if current_str != generation:
                    logger.info("cache_set_skipped_stale", extra={"environment": environment_key})
                    return
                pipe.multi()  # type: ignore[no-untyped-call]
                pipe.set(SNAPSHOT_PREFIX + environment_key, json.dumps(snapshot), ex=self._ttl)
                await pipe.execute()
        except redis.WatchError:
            logger.info("cache_set_skipped_stale", extra={"environment": environment_key})
        except redis.RedisError:
            logger.warning("cache_unavailable", extra={"operation": "set"}, exc_info=True)

    async def invalidate(self, environment_keys: Sequence[str]) -> None:
        if not environment_keys:
            return
        try:
            async with self._client.pipeline(transaction=True) as pipe:
                for key in environment_keys:
                    pipe.incr(GENERATION_PREFIX + key)
                pipe.delete(*(SNAPSHOT_PREFIX + key for key in environment_keys))
                await pipe.execute()
        except redis.RedisError:
            # Worst case the stale snapshot lives until its TTL expires.
            logger.warning("cache_unavailable", extra={"operation": "invalidate"}, exc_info=True)
