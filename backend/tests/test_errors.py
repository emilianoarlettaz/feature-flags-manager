from collections.abc import AsyncIterator

import fakeredis
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app


@pytest_asyncio.fixture
async def broken_db_client() -> AsyncIterator[AsyncClient]:
    # Nothing listens on port 1: every DB call fails with an unexpected connection error.
    settings = Settings(
        database_url="postgresql+asyncpg://flags:flags@127.0.0.1:1/flags",
        outbox_relay_enabled=False,
    )
    app = create_app(settings, redis_client=fakeredis.FakeAsyncRedis())
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await app.state.container.close()


async def test_unexpected_error_uses_envelope_and_request_id(
    broken_db_client: AsyncClient,
) -> None:
    response = await broken_db_client.get("/api/v1/flags", headers={"X-Request-ID": "req-500"})

    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "req-500"
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert error["request_id"] == "req-500"


async def test_readyz_503_when_database_down(broken_db_client: AsyncClient) -> None:
    response = await broken_db_client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"database": "error", "cache": "ok"},
    }
