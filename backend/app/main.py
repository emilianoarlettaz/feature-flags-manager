import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import redis.asyncio as redis
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.audit.outbox_relay import OutboxRelay
from app.adapters.cache.redis_snapshot_cache import RedisSnapshotCache
from app.adapters.db.session import create_engine, create_session_factory
from app.adapters.db.unit_of_work import SqlUnitOfWork
from app.adapters.http import environments, evaluate, flags, health
from app.adapters.http.errors import register_error_handlers
from app.application.evaluation_service import EvaluationService
from app.application.flag_service import FlagService
from app.config import Settings, get_settings
from app.observability import RequestIdMiddleware, configure_logging

API_PREFIX = "/api/v1"


@dataclass
class Container:
    """Composition root: wires adapters into the application services."""

    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis: redis.Redis
    flag_service: FlagService
    evaluation_service: EvaluationService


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


def create_app(
    settings: Settings | None = None, redis_client: redis.Redis | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    container = build_container(settings, redis_client)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        relay_task: asyncio.Task[None] | None = None
        if settings.outbox_relay_enabled:
            relay = OutboxRelay(container.session_factory, settings.outbox_relay_interval_seconds)
            relay_task = asyncio.create_task(relay.run_forever(), name="outbox-relay")
        try:
            yield
        finally:
            if relay_task is not None:
                relay_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await relay_task
            await container.redis.aclose()
            await container.engine.dispose()

    app = FastAPI(
        title="Feature Flag Manager",
        version="0.1.0",
        docs_url=f"{API_PREFIX}/docs",
        openapi_url=f"{API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    app.state.container = container
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(environments.router, prefix=API_PREFIX)
    app.include_router(flags.router, prefix=API_PREFIX)
    app.include_router(evaluate.router, prefix=API_PREFIX)
    return app


app = create_app()
