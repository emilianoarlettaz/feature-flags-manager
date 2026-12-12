import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import asyncpg  # type: ignore[import-untyped]
import fakeredis
import pytest
import pytest_asyncio
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from alembic import command
from app.adapters.db.session import create_engine, create_session_factory
from app.config import Settings
from app.main import create_app

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://flags:flags@localhost:5432/flags_test"
)
BACKEND_DIR = Path(__file__).resolve().parent.parent


async def _ensure_database_exists(url: str) -> None:
    parsed = make_url(url)
    conn = await asyncpg.connect(
        user=parsed.username,
        password=parsed.password,
        host=parsed.host,
        port=parsed.port,
        database="postgres",
    )
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", parsed.database
        )
        if not exists:
            # Identifiers cannot be bound parameters; the name comes from our own config.
            await conn.execute(f'CREATE DATABASE "{parsed.database}"')
    finally:
        await conn.close()


def _run_migrations(url: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(database_url=TEST_DATABASE_URL, outbox_relay_enabled=False)


@pytest_asyncio.fixture(scope="session")
async def engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    await _ensure_database_exists(TEST_DATABASE_URL)
    await asyncio.to_thread(_run_migrations, TEST_DATABASE_URL)
    engine = create_engine(settings)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="session")
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(engine)


@pytest_asyncio.fixture
async def clean_db(engine: AsyncEngine) -> AsyncEngine:
    async with engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE outbox_event, flag_state, feature_flag RESTART IDENTITY CASCADE")
        )
    return engine


@pytest.fixture
def redis_client() -> Any:
    """A fresh in-memory Redis per test. Override to simulate failures."""
    return fakeredis.FakeAsyncRedis()


@pytest_asyncio.fixture
async def client(
    settings: Settings, engine: AsyncEngine, redis_client: Any
) -> AsyncIterator[AsyncClient]:
    app = create_app(settings, redis_client=redis_client)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    await app.state.container.engine.dispose()
