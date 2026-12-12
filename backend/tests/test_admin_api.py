from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.usefixtures("clean_db")

API = "/api/v1"


async def _create(client: AsyncClient, key: str = "new-checkout", **extra: Any) -> Any:
    body = {"key": key, "name": "New checkout", **extra}
    return await client.post(f"{API}/flags", json=body)


async def test_create_returns_201_with_location(client: AsyncClient) -> None:
    response = await _create(client, description="Redesigned checkout")
    assert response.status_code == 201
    assert response.headers["Location"] == f"{API}/flags/new-checkout"
    body = response.json()
    assert body["key"] == "new-checkout"
    assert body["description"] == "Redesigned checkout"
    assert body["states"]["dev"]["enabled"] is False
    assert body["states"]["prod"]["version"] == 1


async def test_create_invalid_key_422_field_error(client: AsyncClient) -> None:
    response = await _create(client, key="New Checkout")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "key" in error["details"]["fields"]


async def test_create_description_too_long_422(client: AsyncClient) -> None:
    response = await _create(client, description="x" * 501)
    assert response.status_code == 422
    assert "description" in response.json()["error"]["details"]["fields"]


async def test_create_unknown_field_422(client: AsyncClient) -> None:
    response = await _create(client, owner="someone")
    assert response.status_code == 422
    assert "owner" in response.json()["error"]["details"]["fields"]


async def test_create_duplicate_409_code(client: AsyncClient) -> None:
    await _create(client)
    response = await _create(client)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "flag_already_exists"


async def test_list_flags_includes_states_per_env(client: AsyncClient) -> None:
    await _create(client)
    response = await client.get(f"{API}/flags")
    assert response.status_code == 200
    flags = response.json()
    assert [f["key"] for f in flags] == ["new-checkout"]
    assert set(flags[0]["states"]) == {"dev", "prod"}


async def test_get_flag(client: AsyncClient) -> None:
    await _create(client)
    response = await client.get(f"{API}/flags/new-checkout")
    assert response.status_code == 200
    assert response.json()["name"] == "New checkout"


async def test_get_unknown_flag_404(client: AsyncClient) -> None:
    response = await client.get(f"{API}/flags/missing-flag")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "flag_not_found"


async def test_toggle_ok_returns_updated_flag(client: AsyncClient) -> None:
    await _create(client)
    response = await client.patch(
        f"{API}/flags/new-checkout/environments/prod", json={"enabled": True, "version": 1}
    )
    assert response.status_code == 200
    states = response.json()["states"]
    assert states["prod"] == {**states["prod"], "enabled": True, "version": 2}
    assert states["dev"]["enabled"] is False


async def test_toggle_stale_version_409_includes_current(client: AsyncClient) -> None:
    await _create(client)
    url = f"{API}/flags/new-checkout/environments/dev"
    await client.patch(url, json={"enabled": True, "version": 1})

    response = await client.patch(url, json={"enabled": False, "version": 1})

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "version_conflict"
    assert error["details"]["current"]["states"]["dev"]["version"] == 2


async def test_toggle_unknown_env_404(client: AsyncClient) -> None:
    await _create(client)
    response = await client.patch(
        f"{API}/flags/new-checkout/environments/staging", json={"enabled": True, "version": 1}
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "environment_not_found"


async def test_toggle_invalid_body_422(client: AsyncClient) -> None:
    await _create(client)
    response = await client.patch(
        f"{API}/flags/new-checkout/environments/dev", json={"enabled": True, "version": 0}
    )
    assert response.status_code == 422
    assert "version" in response.json()["error"]["details"]["fields"]


async def test_actor_header_recorded_in_outbox(client: AsyncClient, engine: AsyncEngine) -> None:
    await _create(client, key="with-actor")
    await client.post(
        f"{API}/flags", json={"key": "alice-flag", "name": "A"}, headers={"X-Actor": "alice"}
    )
    async with engine.connect() as conn:
        rows = (await conn.execute(text("SELECT aggregate_key, payload FROM outbox_event"))).all()
    actors = {r.aggregate_key: r.payload["actor"] for r in rows}
    assert actors == {"with-actor": "anonymous", "alice-flag": "alice"}


async def test_error_body_includes_request_id(client: AsyncClient) -> None:
    response = await client.get(f"{API}/flags/missing-flag", headers={"X-Request-ID": "req-42"})
    assert response.json()["error"]["request_id"] == "req-42"


async def test_text_stored_verbatim(client: AsyncClient) -> None:
    tricky = "'; DROP TABLE feature_flag; -- 🚀 ñ <script>alert(1)</script>"
    created = await _create(client, description=tricky)
    assert created.status_code == 201

    response = await client.get(f"{API}/flags/new-checkout")
    assert response.json()["description"] == tricky
    assert (await client.get(f"{API}/flags")).status_code == 200


async def test_list_environments(client: AsyncClient) -> None:
    response = await client.get(f"{API}/environments")
    assert response.status_code == 200
    assert response.json() == [
        {"key": "dev", "name": "Development"},
        {"key": "prod", "name": "Production"},
    ]


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
async def test_create_blank_name_422(client: AsyncClient, name: str) -> None:
    response = await client.post(f"{API}/flags", json={"key": "new-checkout", "name": name})
    assert response.status_code == 422
    assert "name" in response.json()["error"]["details"]["fields"]


async def test_create_name_is_trimmed(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/flags", json={"key": "new-checkout", "name": "  New checkout  "}
    )
    assert response.status_code == 201
    assert response.json()["name"] == "New checkout"


async def test_malformed_json_reports_body_field(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/flags", content=b'{"key": "x",', headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert list(response.json()["error"]["details"]["fields"]) == ["body"]
