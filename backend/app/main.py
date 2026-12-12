from dataclasses import dataclass

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.cache.null_cache import NullSnapshotCache
from app.adapters.db.session import create_engine, create_session_factory
from app.adapters.db.unit_of_work import SqlUnitOfWork
from app.adapters.http import environments, flags, health
from app.adapters.http.errors import register_error_handlers
from app.application.flag_service import FlagService
from app.config import Settings, get_settings
from app.observability import RequestIdMiddleware, configure_logging

API_PREFIX = "/api/v1"


@dataclass
class Container:
    """Composition root: wires adapters into the application services."""

    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    flag_service: FlagService


def build_container(settings: Settings) -> Container:
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    flag_service = FlagService(lambda: SqlUnitOfWork(session_factory), NullSnapshotCache())
    return Container(engine=engine, session_factory=session_factory, flag_service=flag_service)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Feature Flag Manager",
        version="0.1.0",
        docs_url=f"{API_PREFIX}/docs",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    app.state.container = build_container(settings)
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(environments.router, prefix=API_PREFIX)
    app.include_router(flags.router, prefix=API_PREFIX)
    return app


app = create_app()
