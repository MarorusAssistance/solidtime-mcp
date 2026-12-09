"""log_time, list_time_entries, update_time_entry, delete_time_entry and summarize_time."""

from datetime import UTC, datetime, timedelta

import pytest
from mcp import Client

from solidtime_mcp.server import mcp

pytestmark = pytest.mark.anyio


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


async def call(session, tool, **arguments):
    result = await session.call_tool(tool, arguments)
    assert not result.is_error, result.content[0].text
    return result.structured_content


async def error(session, tool, **arguments) -> str:
    result = await session.call_tool(tool, arguments)
    assert result.is_error
    return result.content[0].text


# --- log_time ----------------------------------------------------------------


async def test_log_with_minutes_in_local_time(solidtime):
    project = solidtime.add_project("Web", billable=True)
    async with Client(mcp) as client:
        data = await call(
            client, "log_time", description="Copy review", start="2026-11-02T16:00", minutes=120, project="web"
        )

    [entry] = solidtime.entries
    assert (entry["start"], entry["end"]) == ("2026-11-02T15:00:00Z", "2026-11-02T17:00:00Z")
    assert entry["project_id"] == project["id"]
    assert entry["billable"] is True
    assert data["entry"]["minutes"] == 120
    assert data["overlapping_entries"] == []


async def test_log_reports_overlaps_without_blocking(solidtime):
    solidtime.add_entry("2026-11-02T15:30:00Z", "2026-11-02T16:00:00Z", description="Call")
    async with Client(mcp) as client:
        data = await call(client, "log_time", description="Design", start="2026-11-02T16:00", end="2026-11-02T18:00")

    assert len(solidtime.entries) == 2
    assert [e["description"] for e in data["overlapping_entries"]] == ["Call"]


async def test_log_with_agent_adds_only_agent_tag(solidtime):
    async with Client(mcp) as client:
        await call(client, "log_time", description="Research", start="2026-11-02T10:00", minutes=30, agent="writer")

    assert solidtime.entries[0]["tags"] == [solidtime.tag_named("agent:writer")["id"]]
    assert solidtime.tag_named("mcp:open") is None


async def test_log_needs_exactly_one_of_end_and_minutes(solidtime):
    async with Client(mcp) as client:
        both = await error(
            client, "log_time", description="x", start="2026-11-02T10:00", end="2026-11-02T11:00", minutes=60
        )
        neither = await error(client, "log_time", description="x", start="2026-11-02T10:00")

    assert "exactly one" in both and "exactly one" in neither
    assert solidtime.entries == []


async def test_log_in_the_future_points_to_start_timer(solidtime):
    async with Client(mcp) as client:
        text = await error(client, "log_time", description="x", start="2999-01-01T10:00", minutes=30)

    assert "start_timer" in text


# --- list_time_entries -------------------------------------------------------


async def test_list_is_newest_first_and_reports_truncation(solidtime):
    for day in range(1, 6):
        solidtime.add_entry(f"2026-11-0{day}T09:00:00Z", f"2026-11-0{day}T10:00:00Z", description=f"Day {day}")
    async with Client(mcp) as client:
        data = await call(client, "list_time_entries", since="2026-11-01", until="2026-11-30", limit=3)

    assert [e["description"] for e in data["entries"]] == ["Day 5", "Day 4", "Day 3"]
    assert data["total"] == 5
    assert data["truncated"] is True


async def test_list_filters_by_project(solidtime):
    web = solidtime.add_project("Web")
    solidtime.add_entry("2026-11-02T09:00:00Z", "2026-11-02T10:00:00Z", project=web, description="Web work")
    solidtime.add_entry("2026-11-02T11:00:00Z", "2026-11-02T12:00:00Z", description="Other work")
    async with Client(mcp) as client:
        data = await call(client, "list_time_entries", since="2026-11-01", project="web")

    assert [e["description"] for e in data["entries"]] == ["Web work"]


# --- update_time_entry / delete_time_entry -----------------------------------


async def test_moving_to_a_task_sets_project_and_billable(solidtime):
    entry = solidtime.add_entry("2026-11-02T09:00:00Z", "2026-11-02T10:00:00Z")
    web = solidtime.add_project("Web", billable=True)
    solidtime.add_task("[T-41] Wireframes", web)
    async with Client(mcp) as client:
        data = await call(client, "update_time_entry", entry_id=entry["id"], task="T-41")

    assert entry["project_id"] == web["id"]
    assert entry["billable"] is True
    assert data["task"] == "[T-41] Wireframes"


async def test_update_changes_only_what_is_passed(solidtime):
    entry = solidtime.add_entry("2026-11-02T09:00:00Z", "2026-11-02T10:00:00Z", description="Old")
    async with Client(mcp) as client:
        await call(client, "update_time_entry", entry_id=entry["id"], end="2026-11-02T12:00")

    assert entry["description"] == "Old"
    assert entry["end"] == "2026-11-02T11:00:00Z"


async def test_update_unknown_entry_suggests_listing(solidtime):
    async with Client(mcp) as client:
        text = await error(client, "update_time_entry", entry_id="nope", description="x")

    assert "list_time_entries" in text


async def test_update_without_changes_is_rejected(solidtime):
    async with Client(mcp) as client:
        text = await error(client, "update_time_entry", entry_id="x")

    assert "Nothing to change" in text


async def test_delete_twice_is_safe(solidtime):
    entry = solidtime.add_entry("2026-11-02T09:00:00Z", "2026-11-02T10:00:00Z")
    async with Client(mcp) as client:
        first = await call(client, "delete_time_entry", entry_id=entry["id"])
        second = await call(client, "delete_time_entry", entry_id=entry["id"])

    assert (first["deleted"], second["deleted"]) == (True, False)
    assert solidtime.entries == []


# --- summarize_time ----------------------------------------------------------


async def test_summary_by_project_is_sorted_with_rate_amounts(solidtime):
    web = solidtime.add_project("Web")
    app = solidtime.add_project("App")
    solidtime.add_entry("2026-10-02T09:00:00Z", "2026-10-02T15:00:00Z", project=web)
    solidtime.add_entry("2026-10-03T09:00:00Z", "2026-10-03T13:00:00Z", project=app)
    async with Client(mcp) as client:
        data = await call(client, "summarize_time", since="2026-10-01", until="2026-10-31T23:59", hourly_rate=40)

    assert data["total_hours"] == 10
    assert data["amount_total"] == 400
    assert data["rate_source"] == "parameter"
    assert [(g["name"], g["hours"], g["amount"]) for g in data["groups"]] == [("Web", 6, 240), ("App", 4, 160)]


async def test_summary_uses_solidtime_rates_when_set(solidtime):
    web = solidtime.add_project("Web", rate=5000)
    solidtime.add_entry("2026-10-02T09:00:00Z", "2026-10-02T11:00:00Z", project=web)
    async with Client(mcp) as client:
        data = await call(client, "summarize_time", since="2026-10-01", until="2026-10-31")

    assert data["rate_source"] == "solidtime"
    assert data["amount_total"] == 100


async def test_summary_defaults_to_this_week(solidtime):
    now = datetime.now(UTC)
    solidtime.add_entry(iso(now - timedelta(minutes=61)), iso(now - timedelta(minutes=1)), description="Recent")
    solidtime.add_entry("2020-01-01T09:00:00Z", "2020-01-01T17:00:00Z", description="Ancient")
    async with Client(mcp) as client:
        data = await call(client, "summarize_time")

    assert data["total_minutes"] == 60
    assert datetime.fromisoformat(data["since"]).weekday() == 0


async def test_summary_with_filter_and_no_dates_covers_all_time(solidtime):
    web = solidtime.add_project("Web")
    solidtime.add_entry("2020-01-01T09:00:00Z", "2020-01-01T17:00:00Z", project=web)
    async with Client(mcp) as client:
        data = await call(client, "summarize_time", project="web")

    assert data["since"] is None
    assert data["total_hours"] == 8


async def test_summary_by_agent_ignores_internal_tags(solidtime):
    async with Client(mcp) as client:
        await call(client, "log_time", description="A", start="2026-11-02T09:00", minutes=60, agent="designer")
        await call(client, "log_time", description="B", start="2026-11-02T09:00", minutes=30, agent="writer")
        await call(client, "start_timer", agent="writer", description="Now")
        data = await call(client, "summarize_time", since="2026-11-01", group_by="agent")

    names = {g["name"]: g["minutes"] for g in data["groups"]}
    assert names["designer"] == 60
    assert names["writer"] >= 30
    assert "mcp:open" not in names and "open" not in str(names)


async def test_summary_by_day_is_chronological(solidtime):
    solidtime.add_entry("2026-11-03T09:00:00Z", "2026-11-03T10:00:00Z")
    solidtime.add_entry("2026-11-02T09:00:00Z", "2026-11-02T12:00:00Z")
    async with Client(mcp) as client:
        data = await call(client, "summarize_time", since="2026-11-01", until="2026-11-30", group_by="day")

    assert [g["name"] for g in data["groups"]] == ["2026-11-02", "2026-11-03"]


async def test_summary_for_unknown_agent_explains(solidtime):
    async with Client(mcp) as client:
        text = await error(client, "summarize_time", agent="ghost")

    assert "has not tracked any time" in text


async def test_summary_by_description_gives_invoice_lines(solidtime):
    solidtime.add_entry("2026-11-02T09:00:00Z", "2026-11-02T11:00:00Z", description="Homepage layout")
    solidtime.add_entry("2026-11-03T09:00:00Z", "2026-11-03T10:00:00Z", description="Homepage layout")
    solidtime.add_entry("2026-11-04T09:00:00Z", "2026-11-04T09:30:00Z", description="")
    async with Client(mcp) as client:
        data = await call(
            client, "summarize_time", since="2026-11-01", until="2026-11-30", group_by="description", hourly_rate=40
        )

    assert [(g["name"], g["hours"], g["amount"]) for g in data["groups"]] == [
        ("Homepage layout", 3, 120),
        ("(no description)", 0.5, 20),
    ]
