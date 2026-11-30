"""Solidtime MCP server.

Run:
  uv run solidtime-mcp                 # stdio (Claude Desktop / Claude Code)
  uv run solidtime-mcp --http          # Streamable HTTP on 127.0.0.1:3001/mcp
  npx @modelcontextprotocol/inspector uv run solidtime-mcp   # MCP Inspector
"""

import inspect
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from typing import Annotated, TypeVar

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from .client import SolidtimeClient
from .config import Settings
from .timeutil import to_local_iso, utcnow
from .tracking import BlockView, Tracker


@dataclass
class AppContext:
    solidtime: SolidtimeClient
    tracker: Tracker


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[AppContext]:
    """A single HTTP client shared for the whole server lifetime."""
    client = SolidtimeClient(Settings.from_env())
    try:
        yield AppContext(solidtime=client, tracker=Tracker(client))
    finally:
        await client.aclose()


mcp = MCPServer(
    "solidtime",
    instructions=(
        "Track time in Solidtime as work blocks, one per agent. Identify yourself with a stable "
        "agent name (in Claude Code use 'claude-code/<repo name>'); parallel sessions need "
        "different names. Track your own work without being asked: call start_timer when you "
        "begin a task, again when the task changes (it closes the previous block) and after each "
        "significant step (it extends the current block). Call stop_timer when the work ends. "
        "After starting or switching, tell the user in one short line what you are logging. "
        "Descriptions are client-facing: describe the work and never mention the agent. Pass "
        "projects and tasks by name; if a name is ambiguous, ask the user. Times without a "
        "timezone are the user's local time; get_active_timer returns the current local time."
    ),
    lifespan=lifespan,
)

F = TypeVar("F", bound=Callable[..., object])


def dedent_doc(fn: F) -> F:
    """Strip docstring indentation: it becomes the tool description the model reads."""
    fn.__doc__ = inspect.cleandoc(fn.__doc__ or "")
    return fn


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
    app_timer: WorkBlock | None = Field(
        description="Timer started by the user in the Solidtime app, if any"
    )
    now: str = Field(description="Current local date and time, ISO 8601")
    timezone: str = Field(description="User's timezone from the Solidtime profile")


class StartResult(BaseModel):
    block: WorkBlock = Field(description="The block now being tracked")
    extended: bool = Field(description="True if an open block for the same work was extended")
    closed_previous: WorkBlock | None = Field(
        description="Block of the same agent closed because the work changed"
    )


class StopResult(BaseModel):
    stopped: bool = Field(description="False if the agent had no open block")
    block: WorkBlock | None
    note: str | None = Field(description="Anything the user should check")


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
@dedent_doc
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


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
@dedent_doc
async def start_timer(
    ctx: Context[AppContext],
    agent: Agent,
    description: Annotated[str, Field(description="What is being done, client-facing. Never the agent name.")],
    project: Annotated[str | None, Field(description="Project name, approximate is fine")] = None,
    task: Annotated[
        str | None, Field(description="Task name or AFFiNE ID like T-42; implies its project")
    ] = None,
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


@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
)
@dedent_doc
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


def main() -> None:
    if "--http" in sys.argv:
        mcp.run(transport="streamable-http", port=3001)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
