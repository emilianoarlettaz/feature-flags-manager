"""Composition root: wires adapters into the application services."""

from dataclasses import dataclass

import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.cache.redis_snapshot_cache import RedisSnapshotCache
from app.adapters.db.session import create_engine, create_session_factory
from app.adapters.db.unit_of_work import SqlUnitOfWork
from app.application.evaluation_service import EvaluationService
from app.application.flag_service import FlagService
from app.config import Settings


@dataclass
class Container:
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis: redis.Redis
    flag_service: FlagService
    evaluation_service: EvaluationService

    async def close(self) -> None:
        await self.redis.aclose()
        await self.engine.dispose()


def build_container(settings: Settings, redis_client: redis.Redis | None = None) -> Container:
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    redis_client = redis_client or redis.Redis.from_url(
        settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5
    )
    cache = RedisSnapshotCache(redis_client, settings.cache_ttl_seconds)

    def uow_factory() -> SqlUnitOfWork:
        return SqlUnitOfWork(session_factory)

    return Container(
        engine=engine,
        session_factory=session_factory,
        redis=redis_client,
        flag_service=FlagService(uow_factory, cache),
        evaluation_service=EvaluationService(uow_factory, cache),
    )
