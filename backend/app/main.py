import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI

from app.adapters.audit.outbox_relay import OutboxRelay
from app.adapters.http import environments, evaluate, flags, health
from app.adapters.http.errors import register_error_handlers
from app.config import Settings, get_settings
from app.container import build_container
from app.observability import RequestIdMiddleware, configure_logging

API_PREFIX = "/api/v1"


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
            await container.close()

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
