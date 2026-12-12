import pytest
from httpx import AsyncClient

from tests.fakes import UnavailableRedis

pytestmark = pytest.mark.usefixtures("clean_db")

API = "/api/v1"


async def _create(client: AsyncClient, key: str) -> None:
    response = await client.post(f"{API}/flags", json={"key": key, "name": key})
    assert response.status_code == 201


async def test_evaluate_returns_snapshot(client: AsyncClient) -> None:
    await _create(client, "new-checkout")
    response = await client.get(f"{API}/evaluate/dev")
    assert response.status_code == 200
    assert response.json() == {"environment": "dev", "flags": {"new-checkout": False}}
    assert response.headers["Cache-Control"] == "max-age=5"
    assert response.headers["ETag"].startswith('"')


async def test_evaluate_reflects_toggle(client: AsyncClient) -> None:
    await _create(client, "new-checkout")
    assert (await client.get(f"{API}/evaluate/dev")).json()["flags"]["new-checkout"] is False

    await client.patch(
        f"{API}/flags/new-checkout/environments/dev", json={"enabled": True, "version": 1}
    )

    assert (await client.get(f"{API}/evaluate/dev")).json()["flags"]["new-checkout"] is True
    assert (await client.get(f"{API}/evaluate/prod")).json()["flags"]["new-checkout"] is False


async def test_new_flag_visible_after_cached_snapshot(client: AsyncClient) -> None:
    await _create(client, "first-flag")
    await client.get(f"{API}/evaluate/prod")  # warm the cache

    await _create(client, "second-flag")

    flags = (await client.get(f"{API}/evaluate/prod")).json()["flags"]
    assert flags == {"first-flag": False, "second-flag": False}


async def test_evaluate_etag_304(client: AsyncClient) -> None:
    await _create(client, "new-checkout")
    first = await client.get(f"{API}/evaluate/dev")
    etag = first.headers["ETag"]

    second = await client.get(f"{API}/evaluate/dev", headers={"If-None-Match": etag})

    assert second.status_code == 304
    assert second.content == b""
    assert second.headers["ETag"] == etag


async def test_evaluate_unknown_env_404(client: AsyncClient) -> None:
    response = await client.get(f"{API}/evaluate/staging")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "environment_not_found"


async def test_evaluate_single_flag(client: AsyncClient) -> None:
    await _create(client, "new-checkout")
    response = await client.get(f"{API}/evaluate/dev/new-checkout")
    assert response.json() == {"key": "new-checkout", "enabled": False}


async def test_evaluate_single_unknown_flag_404(client: AsyncClient) -> None:
    response = await client.get(f"{API}/evaluate/dev/missing-flag")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "flag_not_found"


@pytest.mark.parametrize("redis_client", [UnavailableRedis()])
async def test_evaluate_works_when_redis_down(client: AsyncClient) -> None:
    await _create(client, "new-checkout")
    await client.patch(
        f"{API}/flags/new-checkout/environments/dev", json={"enabled": True, "version": 1}
    )

    response = await client.get(f"{API}/evaluate/dev")

    assert response.status_code == 200
    assert response.json()["flags"] == {"new-checkout": True}
