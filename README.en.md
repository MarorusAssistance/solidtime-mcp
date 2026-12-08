# solidtime-mcp

[![CI](https://github.com/MarorusAssistance/solidtime-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/MarorusAssistance/solidtime-mcp/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)
![MCP SDK](https://img.shields.io/badge/MCP%20SDK-2.x-purple)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

An [MCP (Model Context Protocol)](https://modelcontextprotocol.io) server for
[solidtime](https://www.solidtime.io), the open-source time tracker. It lets AI agents (Claude
Code, Claude on mobile, a multi-agent orchestrator or a local model) check and track working time
on their own, in parallel, without stepping on each other.

[Versión en español](README.md)

> Status: full catalogue (10 tools and 1 resource), tested in CI and against a real solidtime
> instance, packaged with Docker. Next: authentication for internet access and evals with local
> models (see [Roadmap](#roadmap)).

## What it solves

- solidtime has no official MCP server.
- Its API has 80+ operations with UUIDs, strict UTC, `member_id` and required fields a model
  should never have to know about.
- solidtime allows a single running timer per user, which breaks as soon as several agents work in
  parallel.

## Technical highlights

- **Intent-based tools, not one per endpoint.** A catalogue of 10 tools or fewer, designed to work
  with short-context local models too. Full design and rejected alternatives (in Spanish) in
  [`docs/diseno.md`](docs/diseno.md).
- **Per-agent work blocks.** Instead of the single timer, each agent tracks a block that grows while
  it works. Several agents track at once, a crashed agent never inflates hours, and the agent's
  identity lives in internal tags, never in the client-facing description.
- **The model never sees the API's complexity.** Approximate names instead of UUIDs (including task
  IDs such as `T-42`), local time instead of UTC, and organization, member and billable flag
  resolved by the server.
- **Errors the model can act on.** Every error says what to change and, for ambiguous names, lists
  the candidates so the agent asks instead of guessing.
- **Structured output and annotations.** Every tool publishes its `outputSchema` and declares
  whether it is read-only, idempotent or destructive.
- **Network-free tests.** The server is tested in memory with the SDK's MCP client against a fake
  solidtime, in CI on Python 3.11, 3.12 and 3.13.
- **Spec-driven development.** Each change is defined first as a proposal, design and spec with
  scenarios ([`openspec/`](openspec/)).

## Architecture

```mermaid
flowchart LR
    C["MCP clients<br/>Claude Code · claude.ai<br/>orchestrator · local model"] -- "stdio / Streamable HTTP" --> T

    subgraph S["solidtime-mcp"]
        T["server.py<br/>tools, schemas<br/>and instructions"] --> K["tracking.py<br/>per-agent blocks"]
        K --> R["resolve.py<br/>names and task IDs"]
        K --> Z["timeutil.py<br/>local time and UTC"]
        T --> E["catalog.py · entries.py<br/>search, logging<br/>and summaries"]
        E --> K
        K --> H["client.py<br/>httpx, cache, errors"]
    end

    H -- "REST + Bearer token" --> A[("solidtime API")]
```

## Tools

| Tool | Type | Status |
|---|---|---|
| `get_active_timer` | read | ✅ |
| `start_timer` | write | ✅ |
| `stop_timer` | write, idempotent | ✅ |
| `find_projects_and_tasks` | read | ✅ |
| `log_time` | write | ✅ |
| `list_time_entries` | read | ✅ |
| `summarize_time` | read | ✅ |
| `update_time_entry` | write, destructive | ✅ |
| `delete_time_entry` | write, destructive | ✅ |
| `create_project_or_task` | write, idempotent | ✅ |

Plus one resource, `solidtime://projects`: active projects with their client and pending tasks, to
attach as context (with `@` in Claude Code) instead of making the model search for them.

## Example

The user never says "start a timer": the server's `instructions` tell the agent to track its own
work and say so.

```text
User:  Let's do the homepage of the corporate site, it's T-42.
Agent: Tracking time on "[T-42] Homepage layout" (Corporate site, ACME).
```

```json
{
  "tool": "start_timer",
  "arguments": { "agent": "claude-code/web-acme", "description": "Homepage layout", "task": "t42" }
}
```

## Quick start

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/) and a solidtime instance (cloud or
self-hosted) with a personal API token.

```bash
cp .env.example .env        # SOLIDTIME_API_TOKEN and, if not local, SOLIDTIME_BASE_URL
uv sync
uv run pytest -q
claude mcp add solidtime -- uv --directory "$(pwd)" run solidtime-mcp     # Claude Code
npx @modelcontextprotocol/inspector uv --directory "$(pwd)" run solidtime-mcp   # MCP Inspector
uv run solidtime-mcp --http   # Streamable HTTP on 127.0.0.1:3001/mcp (local only, no auth yet)
```

### With Docker

```bash
docker compose up -d --build
curl http://127.0.0.1:3001/health   # ok
claude mcp add --transport http solidtime http://127.0.0.1:3001/mcp
```

- Two-stage uv build, unprivileged user, read-only filesystem and a healthcheck on `/health`.
  `.env` never ends up in the image.
- The container reaches solidtime through `host.docker.internal`. If solidtime is not on port
  8000, set `SOLIDTIME_DOCKER_URL`; solidtime must trust that host
  (`TRUSTED_HOSTS=host.docker.internal` in its configuration).
- Until authentication lands, the port is published on `127.0.0.1` only.
- DNS rebinding protection stays on even when listening on every interface: only `localhost` and
  the hosts in `SOLIDTIME_MCP_ALLOWED_HOSTS` are accepted.

| Variable | Required | Default |
|---|---|---|
| `SOLIDTIME_API_TOKEN` | yes | |
| `SOLIDTIME_BASE_URL` | no | `http://localhost:8000` |
| `SOLIDTIME_ORGANIZATION_ID` | no | the user's first organization |
| `SOLIDTIME_MCP_HOST` | no | `127.0.0.1` (`0.0.0.0` in Docker) |
| `SOLIDTIME_MCP_PORT` | no | `3001` |
| `SOLIDTIME_MCP_ALLOWED_HOSTS` | no | `localhost` only |

## Roadmap

- [x] Work-block tracking with parallel agents
- [x] Name and task-ID resolution, local time, actionable errors
- [x] Search, past time logging, corrections, summaries and amounts
- [x] Projects also exposed as an MCP resource
- [x] HTTP transport in a Docker container with DNS rebinding protection
- [ ] OAuth and internet access through Cloudflare Tunnel
- [ ] Catalogue evals: Claude vs a local model
- [ ] Publish to PyPI and the MCP Registry

## License

[MIT](LICENSE)
