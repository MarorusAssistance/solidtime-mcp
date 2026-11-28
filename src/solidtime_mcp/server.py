"""Solidtime MCP server.

Run:
  uv run solidtime-mcp                 # stdio (Claude Desktop / Claude Code)
  uv run solidtime-mcp --http          # Streamable HTTP en 127.0.0.1:3001/mcp
  npx @modelcontextprotocol/inspector uv run solidtime-mcp   # MCP Inspector
"""

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from pydantic import BaseModel, Field

from .client import SolidtimeClient
from .config import Settings


@dataclass
class AppContext:
    solidtime: SolidtimeClient


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[AppContext]:
    """A single HTTP client shared for the whole server lifetime."""
    client = SolidtimeClient(Settings.from_env())
    try:
        yield AppContext(solidtime=client)
    finally:
        await client.aclose()


mcp = MCPServer(
    "solidtime",
    instructions=(
        "Tools to query and track time in Solidtime. "
        "Before starting a timer, check whether one is already running."
    ),
    lifespan=lifespan,
)


class ActiveTimer(BaseModel):
    running: bool = Field(description="True if a timer is running")
    time_entry_id: str | None = None
    description: str | None = None
    project_id: str | None = None
    started_at: str | None = Field(None, description="Start time in UTC, ISO 8601")
    elapsed_minutes: int | None = None


@mcp.tool()
async def get_active_timer(ctx: Context[AppContext]) -> ActiveTimer:
    """Return the timer the user has running right now, if any.

    Use it before starting or stopping a timer, or when the user asks
    what they are working on or how long they have been at it.
    """
    client = ctx.request_context.lifespan_context.solidtime
    entry = await client.active_time_entry()
    if entry is None:
        return ActiveTimer(running=False)

    start = datetime.fromisoformat(entry["start"].replace("Z", "+00:00"))
    elapsed = int((datetime.now(timezone.utc) - start).total_seconds() // 60)
    return ActiveTimer(
        running=True,
        time_entry_id=entry["id"],
        description=entry.get("description"),
        project_id=entry.get("project_id"),
        started_at=entry["start"],
        elapsed_minutes=elapsed,
    )


# TODO: start_timer, stop_timer, log_time, list_projects, summarize_time.


def main() -> None:
    if "--http" in sys.argv:
        mcp.run(transport="streamable-http", port=3001)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
