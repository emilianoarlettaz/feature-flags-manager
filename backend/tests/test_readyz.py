import pytest
from httpx import AsyncClient

from tests.fakes import UnavailableRedis


async def test_readyz_ok(client: AsyncClient) -> None:
    response = await client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok", "cache": "ok"}}


@pytest.mark.parametrize("redis_client", [UnavailableRedis()])
async def test_readyz_degraded_but_ready_when_redis_down(client: AsyncClient) -> None:
    # Evaluation fails open to Postgres, so the replica can still serve traffic. Returning 503
    # here would make the load balancer drain every replica during a Redis outage.
    response = await client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {
        "status": "degraded",
        "checks": {"database": "ok", "cache": "error"},
    }
