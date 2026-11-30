"""start_timer and stop_timer against the in-memory Solidtime."""

from datetime import datetime, timedelta, timezone

import pytest
from mcp import Client

from fake_solidtime import MEMBER
from solidtime_mcp.server import mcp

pytestmark = pytest.mark.anyio


def iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def open_entries(solidtime):
    open_tag = solidtime.tag_named("mcp:open")
    return [e for e in solidtime.entries if open_tag and open_tag["id"] in e["tags"]]


async def start(client, **arguments):
    result = await client.call_tool("start_timer", arguments)
    assert not result.is_error, result.content[0].text
    return result.structured_content


# --- start_timer -------------------------------------------------------------


async def test_start_creates_zero_length_block_with_tags_and_billable(solidtime):
    acme = solidtime.add_client("ACME")
    solidtime.add_project("Escala Luna", billable=True, client=acme)

    async with Client(mcp) as client:
        data = await start(client, agent="designer", description="Maquetar portada", project="escala luna")

    [entry] = solidtime.entries
    assert entry["member_id"] == MEMBER
    assert entry["start"] == entry["end"]
    assert entry["billable"] is True
    assert entry["description"] == "Maquetar portada"
    assert {solidtime.tag_named("agent:designer")["id"], solidtime.tag_named("mcp:open")["id"]} == set(
        entry["tags"]
    )
    assert data["block"]["project"] == "Escala Luna"
    assert data["block"]["client"] == "ACME"
    assert data["extended"] is False
    assert data["closed_previous"] is None


async def test_agent_name_never_goes_into_the_description(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="claude-code/repo", description="  Fix login bug ")

    assert solidtime.entries[0]["description"] == "Fix login bug"


async def test_same_work_extends_the_open_block(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="designer", description="Cover")
        solidtime.entries[0]["start"] = solidtime.entries[0]["end"] = iso(
            datetime.now(timezone.utc) - timedelta(minutes=20)
        )
        data = await start(client, agent="designer", description="Cover")

    assert len(solidtime.entries) == 1
    assert data["extended"] is True
    assert 19 <= data["block"]["minutes"] <= 21


async def test_different_work_closes_previous_block(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="designer", description="Cover")
        data = await start(client, agent="designer", description="Back cover")

    first, second = solidtime.entries
    assert solidtime.tag_named("mcp:open")["id"] not in first["tags"]
    assert first["end"] == second["start"]
    assert data["closed_previous"]["description"] == "Cover"
    assert [e["id"] for e in open_entries(solidtime)] == [second["id"]]


async def test_parallel_agents_do_not_close_each_other(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="designer", description="Cover")
        await start(client, agent="writer", description="Copy")

    assert len(open_entries(solidtime)) == 2


async def test_stale_block_is_not_stretched(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="designer", description="Cover")
        yesterday = iso(datetime.now(timezone.utc) - timedelta(hours=20))
        solidtime.entries[0]["start"] = solidtime.entries[0]["end"] = yesterday
        data = await start(client, agent="designer", description="Cover")

    first, second = solidtime.entries
    assert data["extended"] is False
    assert first["end"] == yesterday
    assert second["start"] != yesterday


async def test_task_by_affine_id_implies_its_project(solidtime):
    project = solidtime.add_project("Escala Luna", billable=False)
    solidtime.add_task("[T-42] Maquetar portada", project)
    solidtime.add_task("[T-421] Otra cosa", project)

    async with Client(mcp) as client:
        data = await start(client, agent="designer", description="Portada", task="t42")

    entry = solidtime.entries[0]
    assert entry["project_id"] == project["id"]
    assert entry["billable"] is False
    assert data["block"]["task"] == "[T-42] Maquetar portada"


async def test_ambiguous_project_lists_candidates(solidtime):
    solidtime.add_project("Escala Luna")
    solidtime.add_project("Escala Sol")

    async with Client(mcp) as client:
        result = await client.call_tool("start_timer", {"agent": "a", "description": "x", "project": "escala"})

    assert result.is_error
    text = result.content[0].text
    assert "Escala Luna" in text and "Escala Sol" in text
    assert solidtime.entries == []


async def test_unknown_project_suggests_closest(solidtime):
    solidtime.add_project("Escala Luna")

    async with Client(mcp) as client:
        result = await client.call_tool("start_timer", {"agent": "a", "description": "x", "project": "Escala Lna"})

    assert result.is_error
    assert "Closest: Escala Luna" in result.content[0].text


async def test_project_created_after_cache_is_found(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="a", description="warm up the cache")
        solidtime.add_project("New project")
        data = await start(client, agent="a", description="y", project="new project")

    assert data["block"]["project"] == "New project"


async def test_local_start_is_sent_in_utc(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="a", description="x", start="2026-11-28T16:30")

    assert solidtime.entries[0]["start"] == "2026-11-28T15:30:00Z"


async def test_start_in_the_future_is_rejected(solidtime):
    async with Client(mcp) as client:
        result = await client.call_tool("start_timer", {"agent": "a", "description": "x", "start": "2999-01-01T10:00"})

    assert result.is_error
    assert "future" in result.content[0].text
    assert solidtime.entries == []


# --- stop_timer --------------------------------------------------------------


async def test_stop_closes_the_agent_block(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="designer", description="Cover")
        await start(client, agent="writer", description="Copy")
        result = await client.call_tool("stop_timer", {"agent": "designer"})

    data = result.structured_content
    assert data["stopped"] is True
    assert data["block"]["description"] == "Cover"
    assert [e["description"] for e in open_entries(solidtime)] == ["Copy"]


async def test_stop_without_open_block_is_not_an_error(solidtime):
    async with Client(mcp) as client:
        result = await client.call_tool("stop_timer", {"agent": "designer"})

    assert not result.is_error
    assert result.structured_content["stopped"] is False


async def test_stop_twice_is_idempotent(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="designer", description="Cover")
        first = await client.call_tool("stop_timer", {"agent": "designer"})
        second = await client.call_tool("stop_timer", {"agent": "designer"})

    assert first.structured_content["stopped"] is True
    assert second.structured_content["stopped"] is False


async def test_stop_with_end_before_start_changes_nothing(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="designer", description="Cover")
        before = dict(solidtime.entries[0])
        result = await client.call_tool("stop_timer", {"agent": "designer", "end": "2000-01-01T10:00"})

    assert result.is_error
    assert "before the block start" in result.content[0].text
    assert solidtime.entries[0] == before


async def test_stale_block_closes_at_last_update_with_note(solidtime):
    async with Client(mcp) as client:
        await start(client, agent="designer", description="Cover")
        last = iso(datetime.now(timezone.utc) - timedelta(hours=14))
        solidtime.entries[0]["start"] = solidtime.entries[0]["end"] = last
        result = await client.call_tool("stop_timer", {"agent": "designer"})

    assert solidtime.entries[0]["end"] == last
    assert "Ask the user" in result.structured_content["note"]
