# Build: resolve the locked dependencies into a virtual environment.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
WORKDIR /app

# Dependencies first, so code changes reuse this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY README.md LICENSE ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable


# Runtime: only the virtual environment, run by an unprivileged user.
FROM python:3.12-slim-bookworm

RUN useradd --system --uid 10001 --no-create-home app \
    && mkdir /data && chown app:app /data
COPY --from=build --chown=app:app /app/.venv /app/.venv

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    SOLIDTIME_MCP_HOST=0.0.0.0 \
    SOLIDTIME_MCP_PORT=3001 \
    SOLIDTIME_MCP_DATA_DIR=/data

# OAuth clients and token digests; mount a volume so logins survive restarts.
VOLUME /data

USER app
EXPOSE 3001

# slim images have no curl; Python is already there.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ['SOLIDTIME_MCP_PORT']}/health\", timeout=3)"]

CMD ["solidtime-mcp", "--http"]
