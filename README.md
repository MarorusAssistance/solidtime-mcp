# solidtime-mcp

An MCP (Model Context Protocol) server for [solidtime](https://www.solidtime.io), the open-source time tracker. It lets Claude, or any MCP-capable agent (including local models), check, start, stop and summarise your tracked time.

> Status: early work in progress. See the roadmap below.

## Why

- solidtime has no official MCP server.
- Tools are designed around **user intents** ("what am I working on?", "log 2h to client X"), not one tool per REST endpoint. That keeps the tool catalogue small enough for local models with short context windows.

## Tools

| Tool | Type | Status |
|---|---|---|
| `get_active_timer` | read | ✅ |
| `start_timer` | write | ✅ |
| `stop_timer` | write | ✅ |
| `log_time` | write | ⏳ |
| `list_projects` | read | ⏳ |
| `summarize_time` | read | ⏳ |

### Work blocks instead of a single timer

solidtime allows one running timer per user, which breaks as soon as several agents work in parallel. `start_timer` and `stop_timer` therefore track **work blocks**: closed time entries that start with zero length and grow while an agent keeps working. Each block is tagged with its agent (`agent:<name>`), never in the description, so the agent never shows up in anything a client sees. A block left untouched for more than two hours is never stretched over the gap.

## Quick start

```bash
cp .env.example .env        # add your SOLIDTIME_API_TOKEN
uv sync
uv run pytest
npx @modelcontextprotocol/inspector uv --directory "$(pwd)" run solidtime-mcp   # MCP Inspector
```

### Claude Code

```bash
claude mcp add solidtime -- uv --directory "$(pwd)" run solidtime-mcp
```

### Streamable HTTP

```bash
uv run solidtime-mcp --http   # http://127.0.0.1:3001/mcp
```

## Configuration

| Variable | Required | Default |
|---|---|---|
| `SOLIDTIME_API_TOKEN` | yes | |
| `SOLIDTIME_BASE_URL` | no | `http://localhost:8000` |
| `SOLIDTIME_ORGANIZATION_ID` | no | first organization of the user |

## Roadmap

- [ ] Write tools (start/stop/log) with idempotency checks
- [ ] Project/client name resolution
- [ ] Time summaries via `/time-entries/aggregate`
- [ ] Auth for the HTTP transport
- [ ] Evals: Claude vs a local model on the same task set
- [ ] Publish to PyPI and the MCP Registry

## License

MIT
