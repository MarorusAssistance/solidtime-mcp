"""Streamable HTTP settings, DNS rebinding protection and the health route."""

import pytest
from starlette.testclient import TestClient

from solidtime_mcp.config import HttpSettings
from solidtime_mcp.server import mcp

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
}
HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json"}


@pytest.fixture(autouse=True)
def _http_env(monkeypatch):
    for name in ("SOLIDTIME_MCP_HOST", "SOLIDTIME_MCP_PORT", "SOLIDTIME_MCP_ALLOWED_HOSTS"):
        monkeypatch.setenv(name, "")


def serve(*allowed_hosts: str) -> TestClient:
    """The app as the container runs it: bound to every interface."""
    settings = HttpSettings(host="0.0.0.0", port=3001, allowed_hosts=allowed_hosts)
    return TestClient(mcp.streamable_http_app(host=settings.host, transport_security=settings.transport_security()))


def initialize(client: TestClient, host: str):
    return client.post("/mcp", json=INITIALIZE, headers={**HEADERS, "host": host})


def test_defaults():
    settings = HttpSettings.from_env()

    assert (settings.host, settings.port, settings.allowed_hosts) == ("127.0.0.1", 3001, ())


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("SOLIDTIME_MCP_HOST", "0.0.0.0")
    monkeypatch.setenv("SOLIDTIME_MCP_PORT", "8080")
    monkeypatch.setenv("SOLIDTIME_MCP_ALLOWED_HOSTS", " mcp.example.com, other.example ")

    settings = HttpSettings.from_env()

    assert (settings.host, settings.port) == ("0.0.0.0", 8080)
    assert settings.allowed_hosts == ("mcp.example.com", "other.example")


def test_bad_port_names_the_variable(monkeypatch):
    monkeypatch.setenv("SOLIDTIME_MCP_PORT", "abc")

    with pytest.raises(RuntimeError, match="SOLIDTIME_MCP_PORT"):
        HttpSettings.from_env()


def test_local_host_is_served_when_bound_to_all_interfaces():
    with serve() as client:
        assert initialize(client, "localhost:3001").status_code == 200


def test_unknown_host_is_rejected():
    with serve() as client:
        assert initialize(client, "evil.example").status_code == 421


def test_configured_host_is_served():
    with serve("mcp.example.com") as client:
        assert initialize(client, "mcp.example.com").status_code == 200


def test_foreign_origin_is_rejected():
    with serve() as client:
        response = client.post(
            "/mcp", json=INITIALIZE, headers={**HEADERS, "host": "localhost:3001", "origin": "https://evil.example"}
        )

    assert response.status_code == 403


def test_health_does_not_need_solidtime():
    with serve() as client:
        response = client.get("/health")

    assert (response.status_code, response.text) == (200, "ok")
