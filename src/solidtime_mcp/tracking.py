"""Work blocks: how agents track time without Solidtime's single running timer.

Solidtime allows one running timer per user, so parallel agents cannot use it. A work
block is a closed time entry that starts with zero duration and whose end is moved
forward while the agent keeps working. It carries two tags: the agent's tag
("agent:<name>") and OPEN_TAG while it is still open. The agent's identity lives only
in tags, never in the description, because descriptions can reach client invoices.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from .client import SolidtimeClient
from .resolve import ResolutionError, resolve
from .timeutil import from_api, minutes_between, parse_local, to_api, to_local_iso, utcnow

OPEN_TAG = "mcp:open"
AGENT_TAG_PREFIX = "agent:"
# A block untouched for longer than this is not stretched over the gap: it is closed
# at its last end, so a forgotten block can never inflate the tracked time.
STALE_AFTER = timedelta(hours=2)
# Small tolerance for clock differences between the agent and the server.
FUTURE_TOLERANCE = timedelta(minutes=1)
OPEN_BLOCKS_LIMIT = 100

Entry = dict[str, Any]


@dataclass
class BlockView:
    """A time entry described with names and local times, ready for the model."""

    entry_id: str
    agent: str | None
    description: str | None
    project: str | None
    task: str | None
    client: str | None
    start: str
    end: str | None
    minutes: int


@dataclass
class StartOutcome:
    block: BlockView
    extended: bool
    closed_previous: BlockView | None


@dataclass
class StopOutcome:
    stopped: bool
    block: BlockView | None
    note: str | None


def agent_tag_name(agent: str) -> str:
    name = agent.strip()
    if not name:
        raise ToolError("agent must not be empty. Use a stable name such as 'claude-code/<repo>'.")
    return f"{AGENT_TAG_PREFIX}{name}"


class Tracker:
    def __init__(self, client: SolidtimeClient):
        self._client = client

    # --- Tags ----------------------------------------------------------------

    async def tag_id(self, name: str, *, create: bool) -> str | None:
        for refresh in (False, True):
            tags = await self._client.catalog("tags", refresh=refresh)
            for tag in tags:
                if tag["name"] == name:
                    return tag["id"]
        if not create:
            return None
        return (await self._client.create_tag(name))["id"]

    # --- Reading -------------------------------------------------------------

    async def open_blocks(self, agent: str | None = None) -> list[Entry]:
        open_id = await self.tag_id(OPEN_TAG, create=False)
        if open_id is None:
            return []
        entries = await self._client.time_entries({"tag_ids[]": [open_id], "limit": OPEN_BLOCKS_LIMIT})
        entries = [e for e in entries if open_id in (e.get("tags") or [])]
        if agent is not None:
            agent_id = await self.tag_id(agent_tag_name(agent), create=False)
            entries = [e for e in entries if agent_id is not None and agent_id in e["tags"]]
        return sorted(entries, key=lambda e: e["start"])

    async def view(self, entry: Entry) -> BlockView:
        ctx = await self._client.context()
        projects = {p["id"]: p for p in await self._client.catalog("projects")}
        tasks = {t["id"]: t for t in await self._client.catalog("tasks")}
        clients = {c["id"]: c for c in await self._client.catalog("clients")}
        tags = {t["id"]: t["name"] for t in await self._client.catalog("tags")}

        project = projects.get(entry.get("project_id") or "")
        task = tasks.get(entry.get("task_id") or "")
        client = clients.get((project or {}).get("client_id") or "")
        agent = next(
            (
                tags[t][len(AGENT_TAG_PREFIX) :]
                for t in entry.get("tags") or []
                if tags.get(t, "").startswith(AGENT_TAG_PREFIX)
            ),
            None,
        )
        start = from_api(entry["start"])
        end = from_api(entry["end"]) if entry.get("end") else None
        return BlockView(
            entry_id=entry["id"],
            agent=agent,
            description=entry.get("description"),
            project=project["name"] if project else None,
            task=task["name"] if task else None,
            client=client["name"] if client else None,
            start=to_local_iso(start, ctx.timezone),
            end=to_local_iso(end, ctx.timezone) if end else None,
            minutes=minutes_between(start, end or utcnow()),
        )

    # --- Name resolution -----------------------------------------------------

    async def resolve_names(self, project: str | None, task: str | None) -> tuple[Entry | None, Entry | None]:
        """Resolve names, reloading the catalog once if the cached copy has no match."""
        for refresh in (False, True):
            try:
                return await self._resolve_names_once(project, task, refresh=refresh)
            except ResolutionError:
                if refresh:
                    raise
        raise AssertionError("unreachable")

    async def _resolve_names_once(
        self, project: str | None, task: str | None, *, refresh: bool
    ) -> tuple[Entry | None, Entry | None]:
        projects = [p for p in await self._client.catalog("projects", refresh=refresh) if not p.get("is_archived")]
        project_record = resolve(project, projects, "project") if project else None
        if not task:
            return project_record, None

        tasks = await self._client.catalog("tasks", refresh=refresh)
        by_project = {p["id"]: p["name"] for p in projects}
        if project_record is not None:
            tasks = [t for t in tasks if t["project_id"] == project_record["id"]]
        else:
            tasks = [t for t in tasks if t["project_id"] in by_project]
        task_record = resolve(
            task, tasks, "task", label=lambda t: f"{t['name']} ({by_project.get(t['project_id'], '?')})"
        )
        if project_record is None:
            project_record = next(p for p in projects if p["id"] == task_record["project_id"])
        return project_record, task_record

    # --- Writing -------------------------------------------------------------

    async def _close(self, entry: Entry, end: datetime, open_id: str) -> Entry:
        tags = [t for t in entry.get("tags") or [] if t != open_id]
        return await self._client.update_time_entry(entry["id"], {"end": to_api(end), "tags": tags})

    @staticmethod
    def _natural_end(entry: Entry, now: datetime) -> datetime:
        """Now, unless the block was left untouched too long: then its last end."""
        last_end = from_api(entry["end"])
        return last_end if now - last_end > STALE_AFTER else now

    async def start(
        self,
        agent: str,
        description: str,
        project: str | None = None,
        task: str | None = None,
        start: str | None = None,
    ) -> StartOutcome:
        ctx = await self._client.context()
        now = utcnow()
        start_at = parse_local(start, ctx.timezone) if start else now
        if start_at > now + FUTURE_TOLERANCE:
            raise ToolError(
                f"start {to_local_iso(start_at, ctx.timezone)} is in the future. "
                f"Current local time is {to_local_iso(now, ctx.timezone)}."
            )
        description = description.strip()
        if not description:
            raise ToolError("description must not be empty: describe the work in a few words.")

        project_record, task_record = await self.resolve_names(project, task)
        project_id = project_record["id"] if project_record else None
        task_id = task_record["id"] if task_record else None

        open_id = await self.tag_id(OPEN_TAG, create=True)
        agent_id = await self.tag_id(agent_tag_name(agent), create=True)
        assert open_id is not None and agent_id is not None
        current = await self.open_blocks(agent)

        same = [
            e
            for e in current
            if e.get("description") == description
            and e.get("project_id") == project_id
            and e.get("task_id") == task_id
            and now - from_api(e["end"]) <= STALE_AFTER
        ]
        if same and not start:
            block = same[-1]
            for other in current:
                if other["id"] != block["id"]:
                    await self._close(other, self._natural_end(other, now), open_id)
            extended = await self._client.update_time_entry(block["id"], {"end": to_api(now)})
            return StartOutcome(block=await self.view(extended), extended=True, closed_previous=None)

        closed: Entry | None = None
        for previous in current:
            end = max(min(start_at, self._natural_end(previous, now)), from_api(previous["start"]))
            closed = await self._close(previous, end, open_id)

        created = await self._client.create_time_entry(
            {
                "start": to_api(start_at),
                "end": to_api(start_at),
                "description": description,
                "project_id": project_id,
                "task_id": task_id,
                "billable": bool(project_record and project_record.get("is_billable")),
                "tags": [agent_id, open_id],
            }
        )
        return StartOutcome(
            block=await self.view(created),
            extended=False,
            closed_previous=await self.view(closed) if closed else None,
        )

    async def stop(self, agent: str, end: str | None = None) -> StopOutcome:
        ctx = await self._client.context()
        agent_tag_name(agent)
        current = await self.open_blocks(agent)
        if not current:
            return StopOutcome(stopped=False, block=None, note=f"Agent '{agent.strip()}' had no open block.")

        now = utcnow()
        requested = parse_local(end, ctx.timezone) if end else None
        if requested is not None and requested > now + FUTURE_TOLERANCE:
            raise ToolError(
                f"end {to_local_iso(requested, ctx.timezone)} is in the future. "
                f"Current local time is {to_local_iso(now, ctx.timezone)}."
            )
        for entry in current:
            entry_start = from_api(entry["start"])
            if requested is not None and requested < entry_start:
                raise ToolError(
                    f"end {to_local_iso(requested, ctx.timezone)} is before the block start "
                    f"{to_local_iso(entry_start, ctx.timezone)}. Nothing was changed."
                )

        open_id = await self.tag_id(OPEN_TAG, create=False)
        assert open_id is not None
        note = None
        closed: Entry | None = None
        for entry in current:
            natural = self._natural_end(entry, now)
            if requested is None and natural != now:
                note = (
                    "The block was untouched for more than "
                    f"{int(STALE_AFTER.total_seconds() // 3600)} h, so it was closed at its last update. "
                    "Ask the user when the work really ended and fix it if needed."
                )
            closed = await self._close(entry, requested or natural, open_id)
        assert closed is not None
        return StopOutcome(stopped=True, block=await self.view(closed), note=note)
