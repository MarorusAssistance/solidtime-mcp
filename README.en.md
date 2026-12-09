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

> Status: full catalogue (10 tools, 3 prompts and 1 resource), tested in CI and against a real solidtime
> instance, packaged with Docker and protected by OAuth 2.1 for internet access. Next: evals with
> local models (see [Roadmap](#roadmap)).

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
- **Secure remote access.** For claude.ai the server is its own OAuth 2.1 authorization server:
  dynamic client registration limited to trusted redirect URIs, PKCE, rotating tokens stored only
  as hashes and a scrypt password login. Published with Tailscale Funnel or Cloudflare Tunnel,
  with no open ports.
- **Network-free tests.** The server is tested in memory with the SDK's MCP client against a fake
  solidtime, in CI on Python 3.11, 3.12 and 3.13.
- **Spec-driven development.** Each change is defined first as a proposal, design and spec with
  scenarios ([`openspec/`](openspec/)).

## Architecture

```mermaid
flowchart LR
    C["MCP clients<br/>Claude Code · claude.ai<br/>orchestrator · local model"] -- "stdio / Streamable HTTP<br/>+ OAuth 2.1" --> T

    subgraph S["solidtime-mcp"]
        T["server.py<br/>tools, schemas<br/>and instructions"] --> K["tracking.py<br/>per-agent blocks"]
        K --> R["resolve.py<br/>names and task IDs"]
        K --> Z["timeutil.py<br/>local time and UTC"]
        T --> O["auth.py<br/>OAuth and login"]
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

Three prompts, shown as commands by Claude Code and claude.ai so nobody has to know how to ask for
the common things. Each one tells the model which tools to call and how to answer:

| Prompt | Purpose |
|---|---|
| `weekly_summary` | Hours of the week by project and by day, and what is still open |
| `client_invoice` | Invoice lines for a client and month, with amounts, changing nothing |
| `review_day` | Check a day for overlaps, gaps and incomplete entries, fixing only after confirmation |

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
uv run solidtime-mcp --http   # Streamable HTTP on 127.0.0.1:3001/mcp (this machine only without OAuth)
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
- The port is published on `127.0.0.1` only; remote access goes through the tunnel.
- DNS rebinding protection stays on even when listening on every interface: only `localhost`, the
  public host and the hosts in `SOLIDTIME_MCP_ALLOWED_HOSTS` are accepted.

### Remote access with OAuth and Tailscale Funnel or Cloudflare Tunnel

With `SOLIDTIME_MCP_PUBLIC_URL` set, `/mcp` requires OAuth 2.1 and the server publishes the
metadata claude.ai and Claude Code use to connect on their own:

```bash
docker compose run --rm -it mcp solidtime-mcp hash-password   # SOLIDTIME_MCP_PASSWORD_HASH
docker compose --profile tailscale up -d --build   # https://solidtime-mcp.<tailnet>.ts.net
docker compose --profile tunnel up -d --build      # or Cloudflare Tunnel with your own domain
```

Tailscale Funnel needs no domain: the container joins the tailnet and serves HTTPS on a `*.ts.net`
name ([`deploy/tailscale-serve.json`](deploy/tailscale-serve.json)). Funnel, not just the tailnet,
because claude.ai calls from Anthropic's servers.

- Only clients redirecting to claude.ai, claude.com or loopback (plus `SOLIDTIME_MCP_REDIRECT_URIS`)
  can register, so a foreign client can never take a code to its own domain.
- The login page shows which app asks and where it returns, and allows 5 attempts per 15 minutes.
- One-hour access tokens and 30-day rotating refresh tokens, stored only as SHA-256 hashes.
- Opening non-local hosts without authentication refuses to start.

| Variable | Required | Default |
|---|---|---|
| `SOLIDTIME_API_TOKEN` | yes | |
| `SOLIDTIME_BASE_URL` | no | `http://localhost:8000` |
| `SOLIDTIME_ORGANIZATION_ID` | no | the user's first organization |
| `SOLIDTIME_MCP_HOST` | no | `127.0.0.1` (`0.0.0.0` in Docker) |
| `SOLIDTIME_MCP_PORT` | no | `3001` |
| `SOLIDTIME_MCP_ALLOWED_HOSTS` | no | `localhost` only; others require OAuth |
| `SOLIDTIME_MCP_PUBLIC_URL` | for OAuth | no OAuth |
| `SOLIDTIME_MCP_PASSWORD_HASH` | with OAuth | |
| `SOLIDTIME_MCP_DATA_DIR` | no | `~/.solidtime-mcp` (`/data` in Docker) |
| `SOLIDTIME_MCP_REDIRECT_URIS` | no | claude.ai, claude.com and loopback |
| `TAILSCALE_AUTHKEY` | for Tailscale, first run | |
| `TAILSCALE_HOSTNAME` | no | `solidtime-mcp` |
| `CLOUDFLARE_TUNNEL_TOKEN` | for Cloudflare | |

## Roadmap

- [x] Work-block tracking with parallel agents
- [x] Name and task-ID resolution, local time, actionable errors
- [x] Search, past time logging, corrections, summaries and amounts
- [x] Projects also exposed as an MCP resource
- [x] HTTP transport in a Docker container with DNS rebinding protection
- [x] OAuth 2.1 and internet access through Tailscale Funnel or Cloudflare Tunnel
- [ ] Catalogue evals: Claude vs a local model
- [ ] Publish to PyPI and the MCP Registry

## License

[MIT](LICENSE)
