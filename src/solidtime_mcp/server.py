"""Solidtime MCP server.

Run:
  uv run solidtime-mcp                 # stdio (Claude Desktop / Claude Code)
  uv run solidtime-mcp --http          # Streamable HTTP on 127.0.0.1:3001/mcp (SOLIDTIME_MCP_* to change)
  uv run solidtime-mcp hash-password   # hash for SOLIDTIME_MCP_PASSWORD_HASH (OAuth login)
  npx @modelcontextprotocol/inspector uv run solidtime-mcp   # MCP Inspector
"""

import inspect
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Annotated, Literal, TypeVar

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from .auth import OAuthConfig, OwnerAuthProvider, prompt_password_hash
from .catalog import Catalog, CatalogItem
from .client import SolidtimeClient
from .config import HttpSettings, Settings
from .entries import Entries, GroupBy
from .timeutil import to_local_iso, utcnow
from .tracking import BlockView, Tracker


@dataclass
class AppContext:
    solidtime: SolidtimeClient
    tracker: Tracker
    catalog: Catalog
    entries: Entries


# The SDK does not inject Context into static resources, so they read the shared
# application state from here. It is set while the server is running.
_running_app: AppContext | None = None


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[AppContext]:
    """A single HTTP client shared for the whole server lifetime."""
    global _running_app
    client = SolidtimeClient(Settings.from_env())
    tracker = Tracker(client)
    app = AppContext(
        solidtime=client, tracker=tracker, catalog=Catalog(client, tracker), entries=Entries(client, tracker)
    )
    _running_app = app
    try:
        yield app
    finally:
        _running_app = None
        await client.aclose()


INSTRUCTIONS = (
    "Track time in Solidtime as work blocks, one per agent. Identify yourself with a stable "
    "agent name: in Claude Code use 'claude-code/<repo name>'; in chat apps such as claude.ai "
    "use '<project or chat name>-agent', for example 'solidtime-agent'. Parallel sessions need "
    "different names. Track your own work without being asked: call start_timer when you "
    "begin a task, again when the task changes (it closes the previous block) and after each "
    "significant step (it extends the current block). Call stop_timer when the work ends. "
    "After starting or switching, tell the user in one short line what you are logging. "
    "Use log_time for work that already happened and summarize_time for totals and amounts; "
    "never sum entries yourself. Descriptions are client-facing: describe the work and never "
    "mention the agent. Pass projects and tasks by name; if a name is ambiguous, ask the user, "
    "and use find_projects_and_tasks before create_project_or_task. Ask the user before "
    "deleting or rewriting entries. Times without a timezone are the user's local time; "
    "get_active_timer returns the current local time."
)

F = TypeVar("F", bound=Callable[..., object])


# Tools are collected here and added to each server built by create_server().
_TOOLS: list[tuple[Callable[..., object], ToolAnnotations]] = []


def tool(annotations: ToolAnnotations) -> Callable[[F], F]:
    """Register a tool. Its docstring, without indentation, is the description the model reads."""

    def register(fn: F) -> F:
        fn.__doc__ = inspect.cleandoc(fn.__doc__ or "")
        _TOOLS.append((fn, annotations))
        return fn

    return register


Agent = Annotated[
    str,
    Field(description="Your stable agent name, e.g. 'claude-code/solidtime-mcp' or 'designer'."),
]
LocalTime = Annotated[
    str | None,
    Field(description="Local time as YYYY-MM-DDTHH:MM. Defaults to now."),
]


class WorkBlock(BaseModel):
    entry_id: str
    agent: str | None = Field(description="Agent that owns the block; null for the app timer")
    description: str | None
    project: str | None
    task: str | None
    client: str | None
    start: str = Field(description="Local start time, ISO 8601")
    end: str | None = Field(description="Local end time, ISO 8601; null while the app timer runs")
    minutes: int


def _block(view: BlockView) -> WorkBlock:
    return WorkBlock(**asdict(view))


class ActiveTimers(BaseModel):
    running: bool = Field(description="True if any block is open or the app timer is running")
    open_blocks: list[WorkBlock] = Field(description="Open work blocks, oldest first")
    app_timer: WorkBlock | None = Field(description="Timer started by the user in the Solidtime app, if any")
    now: str = Field(description="Current local date and time, ISO 8601")
    timezone: str = Field(description="User's timezone from the Solidtime profile")


class StartResult(BaseModel):
    block: WorkBlock = Field(description="The block now being tracked")
    extended: bool = Field(description="True if an open block for the same work was extended")
    closed_previous: WorkBlock | None = Field(description="Block of the same agent closed because the work changed")


class StopResult(BaseModel):
    stopped: bool = Field(description="False if the agent had no open block")
    block: WorkBlock | None
    note: str | None = Field(description="Anything the user should check")


@tool(ToolAnnotations(read_only_hint=True, open_world_hint=False))
async def get_active_timer(
    ctx: Context[AppContext],
    agent: Annotated[str | None, Field(description="Only blocks of this agent. Omit for all.")] = None,
) -> ActiveTimers:
    """Show what is being tracked right now and the current local date and time.

    Returns the open work blocks of every agent, the timer the user started in the
    Solidtime app if any, and the current local time. Use it before tracking, to turn
    relative dates like 'yesterday' into dates, or when the user asks what is running.
    """
    app = ctx.request_context.lifespan_context
    user = await app.solidtime.context()
    blocks = [_block(await app.tracker.view(e)) for e in await app.tracker.open_blocks(agent)]
    running_entry = await app.solidtime.active_time_entry()
    app_timer = _block(await app.tracker.view(running_entry)) if running_entry else None
    return ActiveTimers(
        running=bool(blocks or app_timer),
        open_blocks=blocks,
        app_timer=app_timer,
        now=to_local_iso(utcnow(), user.timezone),
        timezone=user.timezone.key,
    )


@tool(ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
async def start_timer(
    ctx: Context[AppContext],
    agent: Agent,
    description: Annotated[str, Field(description="What is being done, client-facing. Never the agent name.")],
    project: Annotated[str | None, Field(description="Project name, approximate is fine")] = None,
    task: Annotated[str | None, Field(description="Task name or AFFiNE ID like T-42; implies its project")] = None,
    start: LocalTime = None,
) -> StartResult:
    """Start tracking a work block for an agent, or keep tracking it.

    If the agent's open block has the same description, project and task, it is
    extended to now. Otherwise the open block is closed and a new one starts. Call it
    yourself when work on a task begins, changes or progresses; the user does not
    need to ask.
    """
    outcome = await ctx.request_context.lifespan_context.tracker.start(
        agent, description, project=project, task=task, start=start
    )
    return StartResult(
        block=_block(outcome.block),
        extended=outcome.extended,
        closed_previous=_block(outcome.closed_previous) if outcome.closed_previous else None,
    )


@tool(ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
async def stop_timer(ctx: Context[AppContext], agent: Agent, end: LocalTime = None) -> StopResult:
    """Close the agent's open work block.

    Call it when the work ends or the user stops for the day. Returns stopped=false,
    not an error, if the agent had nothing open.
    """
    outcome = await ctx.request_context.lifespan_context.tracker.stop(agent, end=end)
    return StopResult(
        stopped=outcome.stopped,
        block=_block(outcome.block) if outcome.block else None,
        note=outcome.note,
    )


# --- Catalog -----------------------------------------------------------------


class CatalogMatch(BaseModel):
    kind: str = Field(description="project, task or client")
    name: str
    project: str | None = Field(description="Project of a task")
    client: str | None = Field(description="Client of a project or of a task's project")
    billable: bool | None
    done: bool | None = Field(description="Task finished, or project/client archived")


def _match(item: CatalogItem) -> CatalogMatch:
    return CatalogMatch(**asdict(item))


class SearchResult(BaseModel):
    matches: list[CatalogMatch] = Field(description="Up to 15 matches, best first")
    total: int = Field(description="Number of matches before the limit")


class CreateResult(BaseModel):
    item: CatalogMatch
    created: bool = Field(description="False if it already existed and was returned instead")


@tool(ToolAnnotations(read_only_hint=True, open_world_hint=False))
async def find_projects_and_tasks(
    ctx: Context[AppContext],
    query: Annotated[
        str | None, Field(description="Approximate name or AFFiNE task ID like T-42. Omit to list everything.")
    ] = None,
    kind: Annotated[Literal["project", "task", "client", "any"], Field(description="What to look for")] = "any",
    include_done: Annotated[bool, Field(description="Include finished tasks and archived projects")] = False,
) -> SearchResult:
    """Find projects, tasks and clients by approximate name, or list pending ones.

    Use it for "what tasks are pending?", to check a name before tracking or creating,
    or when the user is unsure of a task ID.
    """
    outcome = await ctx.request_context.lifespan_context.catalog.find(query, kind, include_done)
    return SearchResult(matches=[_match(m) for m in outcome.matches], total=outcome.total)


@tool(ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
async def create_project_or_task(
    ctx: Context[AppContext],
    kind: Annotated[Literal["project", "task"], Field(description="What to create")],
    name: Annotated[str, Field(description="Name. For AFFiNE tasks keep the '[T-42] Title' format.")],
    project: Annotated[str | None, Field(description="Project of the new task; required for tasks")] = None,
    client: Annotated[str | None, Field(description="Existing client of the new project")] = None,
    billable: Annotated[
        bool | None, Field(description="New project is billable. Defaults to true when it has a client.")
    ] = None,
) -> CreateResult:
    """Create a project or a task, unless one with the same name already exists.

    Call find_projects_and_tasks first and confirm with the user before creating.
    """
    outcome = await ctx.request_context.lifespan_context.catalog.create(
        kind, name, project=project, client=client, billable=billable
    )
    return CreateResult(item=_match(outcome.item), created=outcome.created)


# --- Past entries ------------------------------------------------------------


class LogResult(BaseModel):
    entry: WorkBlock
    overlapping_entries: list[WorkBlock] = Field(
        description="Existing entries that overlap the new one. Tell the user; it may be a duplicate."
    )


class EntryList(BaseModel):
    entries: list[WorkBlock] = Field(description="Newest first")
    total: int = Field(description="Entries in the range before the limit")
    truncated: bool


class DeleteResult(BaseModel):
    deleted: bool = Field(description="False if the entry did not exist")
    entry_id: str


@tool(ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
async def log_time(
    ctx: Context[AppContext],
    description: Annotated[str, Field(description="What was done, client-facing. Never the agent name.")],
    start: Annotated[str, Field(description="Local start time as YYYY-MM-DDTHH:MM")],
    end: Annotated[str | None, Field(description="Local end time. Pass end or minutes, not both.")] = None,
    minutes: Annotated[int | None, Field(description="Duration in minutes. Pass end or minutes, not both.")] = None,
    project: Annotated[str | None, Field(description="Project name, approximate is fine")] = None,
    task: Annotated[str | None, Field(description="Task name or AFFiNE ID like T-42; implies its project")] = None,
    agent: Annotated[str | None, Field(description="Agent that did the work, if any")] = None,
) -> LogResult:
    """Record work that already happened, such as "log 2 hours to ACME yesterday afternoon".

    Each call creates a new entry. Overlapping entries are reported, not blocked.
    """
    outcome = await ctx.request_context.lifespan_context.entries.log(
        description, start, end=end, minutes=minutes, project=project, task=task, agent=agent
    )
    return LogResult(entry=_block(outcome.entry), overlapping_entries=[_block(e) for e in outcome.overlapping_entries])


@tool(ToolAnnotations(read_only_hint=True, open_world_hint=False))
async def list_time_entries(
    ctx: Context[AppContext],
    since: Annotated[str, Field(description="Local date or time; entries starting from then")],
    until: Annotated[str | None, Field(description="Local date or time. Defaults to now.")] = None,
    project: Annotated[str | None, Field(description="Only this project")] = None,
    task: Annotated[str | None, Field(description="Only this task")] = None,
    limit: Annotated[int, Field(description="Maximum entries, up to 50")] = 20,
) -> EntryList:
    """List individual time entries in a range, newest first, with their entry_id.

    Use it to review or correct entries. For totals use summarize_time instead.
    """
    outcome = await ctx.request_context.lifespan_context.entries.list_entries(
        since, until=until, project=project, task=task, limit=limit
    )
    return EntryList(entries=[_block(e) for e in outcome.entries], total=outcome.total, truncated=outcome.truncated)


@tool(ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False))
async def update_time_entry(
    ctx: Context[AppContext],
    entry_id: Annotated[str, Field(description="From list_time_entries")],
    description: Annotated[str | None, Field(description="New description")] = None,
    project: Annotated[str | None, Field(description="Move to this project")] = None,
    task: Annotated[str | None, Field(description="Move to this task; implies its project")] = None,
    start: Annotated[str | None, Field(description="New local start time")] = None,
    end: Annotated[str | None, Field(description="New local end time")] = None,
) -> WorkBlock:
    """Correct an existing time entry. Only the fields passed change.

    Confirm with the user before changing entries they did not just mention.
    """
    view = await ctx.request_context.lifespan_context.entries.update(
        entry_id, description=description, project=project, task=task, start=start, end=end
    )
    return _block(view)


@tool(ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False))
async def delete_time_entry(
    ctx: Context[AppContext],
    entry_id: Annotated[str, Field(description="From list_time_entries")],
) -> DeleteResult:
    """Delete a time entry permanently. Ask the user to confirm first."""
    deleted = await ctx.request_context.lifespan_context.entries.delete(entry_id)
    return DeleteResult(deleted=deleted, entry_id=entry_id)


# --- Summary -----------------------------------------------------------------


class SummaryGroupModel(BaseModel):
    name: str
    minutes: int
    hours: float
    amount: float | None = Field(description="In the organization's currency, if known")


class Summary(BaseModel):
    since: str | None = Field(description="Local start of the range; null means since the beginning")
    until: str
    group_by: str
    total_minutes: int
    total_hours: float
    amount_total: float | None
    rate_source: str = Field(description="parameter (hourly_rate), solidtime (rates set there) or none")
    groups: list[SummaryGroupModel] = Field(description="Largest first, or by date for day; at most 30")


@tool(ToolAnnotations(read_only_hint=True, open_world_hint=False))
async def summarize_time(
    ctx: Context[AppContext],
    since: Annotated[
        str | None,
        Field(description="Local date or time. Omitted: this week, or all time if a filter is given."),
    ] = None,
    until: Annotated[str | None, Field(description="Local date or time. Defaults to now.")] = None,
    group_by: Annotated[
        GroupBy, Field(description="How to break down the total; description gives invoice lines")
    ] = "project",
    project: Annotated[str | None, Field(description="Only this project")] = None,
    task: Annotated[str | None, Field(description="Only this task")] = None,
    client: Annotated[str | None, Field(description="Only this client")] = None,
    agent: Annotated[str | None, Field(description="Only time tracked by this agent")] = None,
    hourly_rate: Annotated[
        float | None, Field(description="Rate to compute amounts, e.g. 40 for 40 €/h. Overrides Solidtime rates.")
    ] = None,
) -> Summary:
    """Total tracked time, already aggregated, with optional amounts.

    Use it for "how much this week?", "hours for ACME in October", "how much do I bill
    at 40 €/h?", "which task took longest?", "how much did each agent work?" or, grouped
    by description, the lines of an invoice.
    """
    outcome = await ctx.request_context.lifespan_context.entries.summarize(
        since=since,
        until=until,
        group_by=group_by,
        project=project,
        task=task,
        client=client,
        agent=agent,
        hourly_rate=hourly_rate,
    )
    data = asdict(outcome)
    data["groups"] = [SummaryGroupModel(**g) for g in data["groups"]]
    return Summary(**data)


# --- Resources ---------------------------------------------------------------


async def projects_resource() -> str:
    if _running_app is None:
        raise RuntimeError("The server is not running.")
    client = _running_app.solidtime
    projects = [p for p in await client.catalog("projects") if not p.get("is_archived")]
    tasks = await client.catalog("tasks")
    clients = {c["id"]: c["name"] for c in await client.catalog("clients")}
    if not projects:
        return "# Projects\n\nNo active projects."
    lines = ["# Projects", ""]
    for project in sorted(projects, key=lambda p: p["name"].casefold()):
        owner = clients.get(project.get("client_id") or "")
        billing = "billable" if project.get("is_billable") else "not billable"
        lines.append(f"## {project['name']}" + (f" ({owner})" if owner else "") + f", {billing}")
        pending = sorted(t["name"] for t in tasks if t["project_id"] == project["id"] and not t.get("is_done"))
        lines += [f"- {name}" for name in pending] or ["- No pending tasks"]
        lines.append("")
    return "\n".join(lines)


async def health(request: Request) -> PlainTextResponse:
    """Liveness only: it does not call Solidtime, so a slow Solidtime never restarts the container."""
    return PlainTextResponse("ok")


# --- Prompts -------------------------------------------------------------------
# Chosen by the user (clients show them as commands). Each one spells out which tools to
# call and how to answer, so that small models follow the same steps.


async def weekly_summary(
    week_of: Annotated[str | None, Field(description="Any day of that week as YYYY-MM-DD. Defaults to now.")] = None,
) -> str:
    """Hours of a week by project and by day, and what is still being tracked."""
    if week_of:
        day = _parse_day(week_of)
        if day is None:
            return _ask_again(week_of, "a day like 2026-11-20")
        monday = day - timedelta(days=day.weekday())
        sunday = monday + timedelta(days=6)
        span = f"the week from Monday {monday:%Y-%m-%d} to Sunday {sunday:%Y-%m-%d} "
        span += f"(since={monday:%Y-%m-%d}, until={sunday:%Y-%m-%d}T23:59)"
    else:
        span = "this week (call summarize_time without since or until)"
    return (
        f"Summarize my tracked time for {span}.\n"
        "1. Call get_active_timer to know today's date and whether anything is being tracked.\n"
        "2. Call summarize_time with group_by=project, then with group_by=day, for that range.\n"
        "3. Answer with the total hours, a short table by project, the hours of each day and any open "
        "block or running timer. Do not list individual entries unless I ask."
    )


async def client_invoice(
    client: Annotated[str, Field(description="Client name, approximate is fine")],
    month: Annotated[str, Field(description="Month as YYYY-MM")],
    hourly_rate: Annotated[
        float | None, Field(description="Rate per hour, e.g. 40. Omit to use the rates set in Solidtime.")
    ] = None,
) -> str:
    """Invoice lines for a client and month: hours and amount per description. Changes nothing."""
    span = _month_range(month)
    if span is None:
        return _ask_again(month, "a month like 2026-11")
    first, last = span
    rate = f", hourly_rate={hourly_rate:g}" if hourly_rate is not None else ""
    return (
        f"Prepare the data to invoice {client} for {first:%B %Y}. This is a draft: do not change any entry.\n"
        f"1. Call summarize_time with client={client!r}, since={first:%Y-%m-%d}, until={last:%Y-%m-%d}T23:59, "
        f"group_by=description{rate}. Each group is an invoice line.\n"
        "2. Call it again with group_by=task to show where the hours went.\n"
        "3. Answer with a table of lines (description, hours with two decimals, amount) and the total. "
        "Point out lines without description, lines whose descriptions look like the same work written "
        "differently, and missing amounts (rate_source=none), so I can fix them before invoicing."
    )


async def review_day(
    day: Annotated[str | None, Field(description="Day as YYYY-MM-DD. Defaults to today.")] = None,
) -> str:
    """Check a day's entries for overlaps, gaps and missing data, and fix them after confirmation."""
    when = "today (call get_active_timer to know the date)"
    if day:
        parsed = _parse_day(day)
        if parsed is None:
            return _ask_again(day, "a day like 2026-11-20")
        when = f"{parsed:%Y-%m-%d}"
    return (
        f"Review my time entries for {when}.\n"
        "1. Call list_time_entries with since=<day>T00:00, until=<day>T23:59 and limit=50.\n"
        "2. Point out overlapping entries, gaps longer than 30 minutes between entries, entries without "
        "project and vague descriptions.\n"
        "3. Propose one concrete fix per problem. Apply each fix with update_time_entry or "
        "delete_time_entry only after I confirm it."
    )


def _parse_day(value: str) -> date | None:
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _month_range(value: str) -> tuple[date, date] | None:
    try:
        first = datetime.strptime(value.strip(), "%Y-%m").date()
    except ValueError:
        return None
    next_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first, next_month - timedelta(days=1)


def _ask_again(value: str, expected: str) -> str:
    # A prompt error reaches the user as a generic failure; asking keeps the conversation going.
    return f"'{value}' is not a valid date for this request. Ask me for {expected}, then do the request."


# --- Server -------------------------------------------------------------------


def create_server(oauth: OAuthConfig | None = None) -> MCPServer:
    """The MCP server, protected by OAuth when oauth is given (HTTP transport only)."""
    provider = OwnerAuthProvider(oauth) if oauth else None
    server = MCPServer(
        "solidtime",
        instructions=INSTRUCTIONS,
        lifespan=lifespan,
        auth=oauth.auth_settings() if oauth else None,
        auth_server_provider=provider,
    )
    for fn, annotations in _TOOLS:
        server.tool(annotations=annotations)(fn)
    server.resource(
        "solidtime://projects",
        name="projects",
        description="Active projects with their client and pending tasks, to attach as context.",
        mime_type="text/markdown",
    )(projects_resource)
    server.prompt(title="Weekly summary")(weekly_summary)
    server.prompt(title="Invoice data for a client")(client_invoice)
    server.prompt(title="Review a day")(review_day)
    server.custom_route("/health", methods=["GET"])(health)
    if provider:
        server.custom_route("/login", methods=["GET", "POST"])(provider.login_page)
    return server


# Unauthenticated server for stdio and in-memory tests.
mcp = create_server()


def main() -> None:
    if sys.argv[1:2] == ["hash-password"]:
        print(prompt_password_hash())
    elif "--http" in sys.argv:
        oauth = OAuthConfig.from_env()
        http = HttpSettings.from_env().with_public_host(oauth.host if oauth else None)
        create_server(oauth).run(
            transport="streamable-http",
            host=http.host,
            port=http.port,
            transport_security=http.transport_security(),
        )
    else:
        mcp.run()


if __name__ == "__main__":
    main()
