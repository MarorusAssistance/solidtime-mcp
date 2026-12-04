"""find_projects_and_tasks, create_project_or_task and the projects resource."""

import pytest
from mcp import Client

from solidtime_mcp.server import mcp

pytestmark = pytest.mark.anyio


async def call(session, tool, **arguments):
    result = await session.call_tool(tool, arguments)
    assert not result.is_error, result.content[0].text
    return result.structured_content


@pytest.fixture
def seeded(solidtime):
    acme = solidtime.add_client("ACME")
    web = solidtime.add_project("Web corporativa", client=acme)
    old = solidtime.add_project("Old site")
    old["is_archived"] = True
    solidtime.add_task("[T-42] Maquetar portada", web)
    done = solidtime.add_task("[T-41] Wireframes", web)
    done["is_done"] = True
    solidtime.add_task("Legacy fixes", old)
    return solidtime


# --- find_projects_and_tasks -------------------------------------------------


async def test_pending_tasks_skip_done_and_archived(seeded):
    async with Client(mcp) as client:
        data = await call(client, "find_projects_and_tasks", kind="task")

    assert [m["name"] for m in data["matches"]] == ["[T-42] Maquetar portada"]
    assert data["matches"][0]["project"] == "Web corporativa"
    assert data["matches"][0]["client"] == "ACME"


async def test_include_done_shows_everything(seeded):
    async with Client(mcp) as client:
        data = await call(client, "find_projects_and_tasks", kind="task", include_done=True)

    assert data["total"] == 3


async def test_find_by_affine_id(seeded):
    async with Client(mcp) as client:
        data = await call(client, "find_projects_and_tasks", query="T42")

    assert [(m["kind"], m["name"]) for m in data["matches"]] == [("task", "[T-42] Maquetar portada")]


async def test_typo_returns_close_names(seeded):
    async with Client(mcp) as client:
        data = await call(client, "find_projects_and_tasks", query="web corporatva", kind="project")

    assert [m["name"] for m in data["matches"]] == ["Web corporativa"]


# --- create_project_or_task --------------------------------------------------


async def test_create_task_in_project(seeded):
    async with Client(mcp) as client:
        data = await call(client, "create_project_or_task", kind="task", name="Revisar textos", project="web")

    assert data["created"] is True
    assert data["item"]["project"] == "Web corporativa"
    assert any(t["name"] == "Revisar textos" for t in seeded.tasks)


async def test_create_existing_project_returns_it(seeded):
    async with Client(mcp) as client:
        data = await call(client, "create_project_or_task", kind="project", name="WEB  Corporativa")

    assert data["created"] is False
    assert len([p for p in seeded.projects if p["name"] == "Web corporativa"]) == 1


async def test_new_project_with_client_is_billable_and_has_color(seeded):
    async with Client(mcp) as client:
        data = await call(client, "create_project_or_task", kind="project", name="App", client="acme")

    project = next(p for p in seeded.projects if p["name"] == "App")
    assert project["is_billable"] is True
    assert project["color"].startswith("#")
    assert data["item"]["client"] == "ACME"


async def test_task_without_project_is_rejected(seeded):
    async with Client(mcp) as client:
        result = await client.call_tool("create_project_or_task", {"kind": "task", "name": "x"})

    assert result.is_error
    assert "project is required" in result.content[0].text


# --- resource ----------------------------------------------------------------


async def test_projects_resource_lists_active_projects_and_pending_tasks(seeded):
    async with Client(mcp) as client:
        result = await client.read_resource("solidtime://projects")

    text = result.contents[0].text
    assert "## Web corporativa (ACME), billable" in text
    assert "- [T-42] Maquetar portada" in text
    assert "Wireframes" not in text
    assert "Old site" not in text
