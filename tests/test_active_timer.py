"""In-memory tests: Client(mcp) connects to the server without a subprocess or port.

The `solidtime` fixture routes every httpx call to an in-memory fake, so Solidtime
does not need to be running.
"""

from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx
from mcp import Client

from solidtime_mcp.server import mcp

pytestmark = pytest.mark.anyio


def iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def test_nothing_running(solidtime):
    async with Client(mcp) as client:
        result = await client.call_tool("get_active_timer", {})

    data = result.structured_content
    assert data["running"] is False
    assert data["open_blocks"] == []
    assert data["app_timer"] is None
    assert data["timezone"] == "Europe/Madrid"
    assert datetime.fromisoformat(data["now"]).utcoffset() is not None


async def test_app_timer_is_reported_with_names(solidtime):
    project = solidtime.add_project("Escala Luna")
    started = datetime.now(timezone.utc) - timedelta(minutes=30)
    solidtime.active = {
        "id": "te-1",
        "start": iso(started),
        "end": None,
        "description": "Rework web",
        "project_id": project["id"],
        "task_id": None,
        "tags": [],
    }
    async with Client(mcp) as client:
        result = await client.call_tool("get_active_timer", {})

    data = result.structured_content
    assert data["running"] is True
    timer = data["app_timer"]
    assert timer["entry_id"] == "te-1"
    assert timer["project"] == "Escala Luna"
    assert timer["agent"] is None
    assert timer["end"] is None
    assert 29 <= timer["minutes"] <= 31
    assert solidtime.requests[0].headers["Authorization"] == "Bearer test-token"


async def test_open_blocks_are_listed_per_agent(solidtime):
    async with Client(mcp) as client:
        await client.call_tool("start_timer", {"agent": "designer", "description": "Cover"})
        await client.call_tool("start_timer", {"agent": "writer", "description": "Copy"})
        everyone = (await client.call_tool("get_active_timer", {})).structured_content
        writer = (await client.call_tool("get_active_timer", {"agent": "writer"})).structured_content

    assert sorted(b["agent"] for b in everyone["open_blocks"]) == ["designer", "writer"]
    assert [b["agent"] for b in writer["open_blocks"]] == ["writer"]


@respx.mock
async def test_invalid_token_reaches_the_model():
    respx.route(host="solidtime.test").mock(
        return_value=httpx.Response(401, json={"message": "Unauthenticated."})
    )
    async with Client(mcp) as client:
        result = await client.call_tool("get_active_timer", {})

    assert result.is_error
    assert "SOLIDTIME_API_TOKEN" in result.content[0].text
