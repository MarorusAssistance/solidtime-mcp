"""In-memory tests: Client(mcp) connects to the server without a subprocess or port.

respx intercepts the httpx calls, so Solidtime does not need to be running.
"""

import httpx
import pytest
import respx
from mcp import Client

from solidtime_mcp.server import mcp

BASE = "http://solidtime.test/api/v1"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("SOLIDTIME_BASE_URL", "http://solidtime.test")
    monkeypatch.setenv("SOLIDTIME_API_TOKEN", "test-token")


@pytest.mark.anyio
@respx.mock
async def test_no_active_timer():
    respx.get(f"{BASE}/users/me/time-entries/active").mock(
        return_value=httpx.Response(404, json={"message": "Not found"})
    )
    async with Client(mcp) as client:
        result = await client.call_tool("get_active_timer", {})
    assert result.structured_content["running"] is False


@pytest.mark.anyio
@respx.mock
async def test_active_timer_running():
    route = respx.get(f"{BASE}/users/me/time-entries/active").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "id": "te-1",
                    "start": "2026-11-26T09:00:00Z",
                    "end": None,
                    "description": "Rework web Maroru's",
                    "project_id": "p-1",
                }
            },
        )
    )
    async with Client(mcp) as client:
        result = await client.call_tool("get_active_timer", {})

    data = result.structured_content
    assert data["running"] is True
    assert data["time_entry_id"] == "te-1"
    assert data["elapsed_minutes"] >= 0
    assert route.calls.last.request.headers["Authorization"] == "Bearer test-token"


@pytest.mark.anyio
@respx.mock
async def test_invalid_token_is_reported_as_tool_error():
    respx.get(f"{BASE}/users/me/time-entries/active").mock(
        return_value=httpx.Response(401, json={"message": "Unauthenticated."})
    )
    async with Client(mcp) as client:
        result = await client.call_tool("get_active_timer", {})
    assert result.is_error
