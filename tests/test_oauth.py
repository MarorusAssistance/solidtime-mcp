"""OAuth over the HTTP transport: registration, owner login, tokens and configuration."""

import base64
import hashlib
import json
import secrets
import sqlite3
from urllib.parse import parse_qs, urlparse

import pytest
from starlette.testclient import TestClient

from solidtime_mcp import auth
from solidtime_mcp.auth import OAuthConfig
from solidtime_mcp.config import HttpSettings
from solidtime_mcp.server import create_server

PUBLIC = "https://mcp.example.com"
RESOURCE = f"{PUBLIC}/mcp"
CLAUDE = "https://claude.ai/api/mcp/auth_callback"
PASSWORD = "correct horse battery staple"
MCP_HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
}


@pytest.fixture(autouse=True)
def _cheap_scrypt(monkeypatch):
    """Production cost is deliberately slow; tests only need the same code path."""
    monkeypatch.setattr(auth, "SCRYPT_N", 2**10)


@pytest.fixture
def config(tmp_path):
    return OAuthConfig(public_url=PUBLIC, password_hash=auth.hash_password(PASSWORD), data_dir=tmp_path)


@pytest.fixture
def client(config):
    http = HttpSettings(host="0.0.0.0", port=3001, allowed_hosts=()).with_public_host(config.host)
    app = create_server(config).streamable_http_app(host=http.host, transport_security=http.transport_security())
    with TestClient(app, base_url=PUBLIC, follow_redirects=False) as test_client:
        yield test_client


def register(client, redirect_uri=CLAUDE):
    return client.post(
        "/register",
        json={
            "client_name": "Claude",
            "redirect_uris": [redirect_uri],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
    )


def pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def start_login(client, client_id, challenge, resource=RESOURCE):
    response = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": CLAUDE,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "xyz",
            "resource": resource,
        },
    )
    return response


def login_request_id(response) -> str:
    location = urlparse(response.headers["location"])
    assert location.path == "/login"
    return parse_qs(location.query)["request"][0]


def submit(client, request_id, password=PASSWORD, action="allow"):
    return client.post("/login", data={"request": request_id, "password": password, "action": action})


def redirect_params(response) -> dict[str, str]:
    location = response.headers["location"]
    assert location.startswith(CLAUDE)
    return {k: v[0] for k, v in parse_qs(urlparse(location).query).items()}


def authorize(client):
    """Register, log in and return (client_id, code, verifier)."""
    client_id = register(client).json()["client_id"]
    verifier, challenge = pkce()
    request_id = login_request_id(start_login(client, client_id, challenge))
    code = redirect_params(submit(client, request_id))["code"]
    return client_id, code, verifier


def exchange(client, client_id, code, verifier):
    return client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": CLAUDE,
            "client_id": client_id,
            "resource": RESOURCE,
        },
    )


def refresh(client, client_id, refresh_token):
    return client.post(
        "/token", data={"grant_type": "refresh_token", "refresh_token": refresh_token, "client_id": client_id}
    )


def call_mcp(client, token):
    return client.post("/mcp", json=INITIALIZE, headers={**MCP_HEADERS, "authorization": f"Bearer {token}"})


# --- Discovery and protection --------------------------------------------------


def test_mcp_without_token_points_to_metadata(client):
    response = client.post("/mcp", json=INITIALIZE, headers=MCP_HEADERS)

    assert response.status_code == 401
    assert "oauth-protected-resource" in response.headers["www-authenticate"]


def test_metadata_describes_this_server(client):
    resource = client.get("/.well-known/oauth-protected-resource/mcp").json()
    server = client.get("/.well-known/oauth-authorization-server").json()

    assert resource["resource"] == RESOURCE
    assert resource["authorization_servers"][0].rstrip("/") == PUBLIC
    assert server["registration_endpoint"] == f"{PUBLIC}/register"
    assert "S256" in server["code_challenge_methods_supported"]


def test_health_stays_public(client):
    assert client.get("/health").status_code == 200


# --- Registration ----------------------------------------------------------------


def test_claude_and_loopback_clients_can_register(client):
    assert register(client).status_code == 201
    assert register(client, "http://localhost:53682/callback").status_code == 201


def test_foreign_redirect_uri_is_refused(client):
    response = register(client, "https://evil.example/callback")

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_redirect_uri"


def test_extra_redirect_uri_from_config(tmp_path):
    config = OAuthConfig(PUBLIC, "x", tmp_path, extra_redirect_uris=("https://my.app/cb",))

    assert config.redirect_uri_allowed("https://my.app/cb")
    assert not config.redirect_uri_allowed("https://my.app/other")
    assert not config.redirect_uri_allowed("https://localhost/cb")


# --- Login -----------------------------------------------------------------------


def test_login_page_names_the_client_and_destination(client):
    client_id = register(client).json()["client_id"]
    request_id = login_request_id(start_login(client, client_id, pkce()[1]))

    page = client.get("/login", params={"request": request_id})

    assert page.status_code == 200
    assert "Claude" in page.text and "claude.ai" in page.text
    assert page.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]


def test_wrong_password_gives_no_code(client):
    client_id = register(client).json()["client_id"]
    request_id = login_request_id(start_login(client, client_id, pkce()[1]))

    response = submit(client, request_id, password="nope")

    assert response.status_code == 401
    assert "location" not in response.headers
    assert "Wrong password" in response.text


def test_correct_password_returns_code_and_state(client):
    client_id = register(client).json()["client_id"]
    request_id = login_request_id(start_login(client, client_id, pkce()[1]))

    params = redirect_params(submit(client, request_id))

    assert params["state"] == "xyz"
    assert params["code"]


def test_too_many_failures_lock_the_login(client):
    client_id = register(client).json()["client_id"]
    request_id = login_request_id(start_login(client, client_id, pkce()[1]))
    for _ in range(auth.MAX_FAILURES):
        submit(client, request_id, password="nope")

    response = submit(client, request_id)

    assert response.status_code == 429


def test_deny_returns_access_denied(client):
    client_id = register(client).json()["client_id"]
    request_id = login_request_id(start_login(client, client_id, pkce()[1]))

    params = redirect_params(submit(client, request_id, password="", action="deny"))

    assert params == {"error": "access_denied", "state": "xyz"}


def test_unknown_login_request_is_expired(client):
    assert client.get("/login", params={"request": "nope"}).status_code == 400


def test_foreign_resource_is_refused(client):
    client_id = register(client).json()["client_id"]

    response = start_login(client, client_id, pkce()[1], resource="https://other.example/mcp")

    assert redirect_params(response)["error"] == "invalid_target"


# --- Tokens ----------------------------------------------------------------------


def test_full_flow_gives_access_to_mcp(client):
    client_id, code, verifier = authorize(client)

    tokens = exchange(client, client_id, code, verifier).json()

    assert tokens["token_type"] == "Bearer"
    assert tokens["expires_in"] == auth.ACCESS_TTL
    assert call_mcp(client, tokens["access_token"]).status_code == 200


def test_wrong_verifier_is_refused(client):
    client_id, code, _ = authorize(client)

    assert exchange(client, client_id, code, "wrong-verifier-" * 4).status_code == 400


def test_code_is_single_use(client):
    client_id, code, verifier = authorize(client)
    exchange(client, client_id, code, verifier)

    assert exchange(client, client_id, code, verifier).status_code == 400


def test_refresh_rotates(client):
    client_id, code, verifier = authorize(client)
    first = exchange(client, client_id, code, verifier).json()

    second = refresh(client, client_id, first["refresh_token"])

    assert second.status_code == 200
    assert call_mcp(client, second.json()["access_token"]).status_code == 200
    assert refresh(client, client_id, first["refresh_token"]).status_code == 400


def test_revoking_ends_access_and_refresh(client):
    client_id, code, verifier = authorize(client)
    tokens = exchange(client, client_id, code, verifier).json()

    # The SDK's revocation form requires client_secret even for public clients.
    revoked = client.post(
        "/revoke", data={"token": tokens["access_token"], "client_id": client_id, "client_secret": ""}
    )

    assert revoked.status_code == 200

    assert call_mcp(client, tokens["access_token"]).status_code == 401
    assert refresh(client, client_id, tokens["refresh_token"]).status_code == 400


def test_tokens_survive_a_restart_and_are_stored_hashed(config, client):
    client_id, code, verifier = authorize(client)
    tokens = exchange(client, client_id, code, verifier).json()

    restarted = create_server(config).streamable_http_app(
        host="0.0.0.0", transport_security=HttpSettings("0.0.0.0", 3001, (config.host,)).transport_security()
    )
    with TestClient(restarted, base_url=PUBLIC) as again:
        assert call_mcp(again, tokens["access_token"]).status_code == 200

    stored = json.dumps(sqlite3.connect(config.data_dir / "oauth.sqlite3").execute("SELECT * FROM tokens").fetchall())
    assert tokens["access_token"] not in stored and tokens["refresh_token"] not in stored


# --- Configuration ----------------------------------------------------------------


@pytest.fixture
def oauth_env(monkeypatch, tmp_path):
    for name in ("SOLIDTIME_MCP_PUBLIC_URL", "SOLIDTIME_MCP_PASSWORD_HASH", "SOLIDTIME_MCP_REDIRECT_URIS"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("SOLIDTIME_MCP_DATA_DIR", str(tmp_path))
    return monkeypatch


def test_no_public_url_means_no_oauth(oauth_env):
    assert OAuthConfig.from_env() is None


def test_public_url_needs_a_password_hash(oauth_env):
    oauth_env.setenv("SOLIDTIME_MCP_PUBLIC_URL", PUBLIC)

    with pytest.raises(RuntimeError, match="hash-password"):
        OAuthConfig.from_env()


@pytest.mark.parametrize("url", ["http://mcp.example.com", "https://mcp.example.com/mcp", "mcp.example.com"])
def test_public_url_must_be_an_https_origin(oauth_env, url):
    oauth_env.setenv("SOLIDTIME_MCP_PUBLIC_URL", url)
    oauth_env.setenv("SOLIDTIME_MCP_PASSWORD_HASH", auth.hash_password(PASSWORD))

    with pytest.raises(RuntimeError, match="SOLIDTIME_MCP_PUBLIC_URL"):
        OAuthConfig.from_env()


def test_valid_config(oauth_env):
    oauth_env.setenv("SOLIDTIME_MCP_PUBLIC_URL", PUBLIC + "/")
    oauth_env.setenv("SOLIDTIME_MCP_PASSWORD_HASH", auth.hash_password(PASSWORD))

    config = OAuthConfig.from_env()

    assert (config.public_url, config.resource_url, config.host) == (PUBLIC, RESOURCE, "mcp.example.com")


def test_open_hosts_without_oauth_refuse_to_start():
    with pytest.raises(RuntimeError, match="SOLIDTIME_MCP_PUBLIC_URL"):
        HttpSettings("0.0.0.0", 3001, ("minipc.lan",)).with_public_host(None)


def test_password_hash_round_trip():
    encoded = auth.hash_password(PASSWORD)

    assert auth.verify_password(PASSWORD, encoded)
    assert not auth.verify_password(PASSWORD + "!", encoded)
    assert not auth.verify_password(PASSWORD, "not-a-hash")
    assert "$" not in encoded
