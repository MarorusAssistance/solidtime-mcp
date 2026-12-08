"""OAuth 2.1 for the HTTP transport. The server is its own authorization server.

There is a single user, the owner, who logs in with a password whose scrypt hash lives
in the environment. Clients register themselves (dynamic client registration, which
claude.ai uses) but only with redirect URIs from an allowlist: even if the owner were
tricked into approving a stranger's client, the code could only travel to claude.ai or
to a loopback address.

The SDK serves the metadata, /authorize, /token, /register and /revoke endpoints and
checks PKCE and redirect URIs. This module decides who logs in and stores clients and
tokens. Tokens are random and opaque; only their SHA-256 is stored.
"""

import base64
import getpass
import hashlib
import hmac
import html
import json
import os
import secrets
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import anyio.to_thread
from dotenv import load_dotenv
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    construct_redirect_uri,
)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from .config import PROJECT_ROOT

SCOPE = "solidtime"
OWNER = "owner"
ACCESS_TTL = 60 * 60
REFRESH_TTL = 30 * 24 * 60 * 60
CODE_TTL = 5 * 60
LOGIN_TTL = 10 * 60
MAX_FAILURES = 5
FAILURE_WINDOW = 15 * 60
MAX_CLIENTS = 100
ABANDONED_CLIENT_AGE = 24 * 60 * 60

CLAUDE_REDIRECT_URIS = (
    "https://claude.ai/api/mcp/auth_callback",
    "https://claude.com/api/mcp/auth_callback",
)
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
DOCUMENTATION_URL = "https://github.com/MarorusAssistance/solidtime-mcp"


# --- Password ----------------------------------------------------------------

# scrypt cost: about 100 ms and 32 MiB per check, which makes guessing expensive.
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
SCRYPT_MAXMEM = 64 * 1024 * 1024


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    """Format 'scrypt:n:r:p:salt:hash'. No '$', so .env files and compose leave it alone."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=SCRYPT_MAXMEM, dklen=32
    )
    return f"scrypt:{SCRYPT_N}:{SCRYPT_R}:{SCRYPT_P}:{_b64(salt)}:{_b64(digest)}"


def _parse_hash(encoded: str) -> tuple[int, int, int, bytes, bytes] | None:
    try:
        scheme, n, r, p, salt, digest = encoded.split(":")
        if scheme != "scrypt":
            return None
        return int(n), int(r), int(p), _unb64(salt), _unb64(digest)
    except ValueError:
        return None


def verify_password(password: str, encoded: str) -> bool:
    parsed = _parse_hash(encoded)
    if parsed is None:
        return False
    n, r, p, salt, expected = parsed
    candidate = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=SCRYPT_MAXMEM, dklen=len(expected))
    return hmac.compare_digest(candidate, expected)


def prompt_password_hash() -> str:
    """For `solidtime-mcp hash-password`: ask twice, print only the hash."""
    password = getpass.getpass("Password for the OAuth login: ")
    if len(password) < 12:
        raise SystemExit("Use at least 12 characters.")
    if getpass.getpass("Repeat it: ") != password:
        raise SystemExit("The passwords do not match.")
    return hash_password(password)


# --- Configuration -----------------------------------------------------------


@dataclass(frozen=True)
class OAuthConfig:
    public_url: str
    password_hash: str
    data_dir: Path
    extra_redirect_uris: tuple[str, ...] = ()

    @property
    def resource_url(self) -> str:
        return f"{self.public_url}/mcp"

    @property
    def host(self) -> str:
        return urlparse(self.public_url).hostname or ""

    @classmethod
    def from_env(cls) -> "OAuthConfig | None":
        """None when SOLIDTIME_MCP_PUBLIC_URL is not set: the server then runs without OAuth."""
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        public_url = os.environ.get("SOLIDTIME_MCP_PUBLIC_URL", "").strip().rstrip("/")
        if not public_url:
            return None
        parsed = urlparse(public_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise RuntimeError(f"SOLIDTIME_MCP_PUBLIC_URL must look like https://mcp.example.com, got '{public_url}'.")
        if parsed.scheme != "https" and parsed.hostname not in LOOPBACK_HOSTS:
            raise RuntimeError("SOLIDTIME_MCP_PUBLIC_URL must use https unless it is localhost.")
        if parsed.path or parsed.query or parsed.fragment:
            raise RuntimeError("SOLIDTIME_MCP_PUBLIC_URL must not have a path: the server adds /mcp itself.")
        password_hash = os.environ.get("SOLIDTIME_MCP_PASSWORD_HASH", "").strip()
        if _parse_hash(password_hash) is None:
            raise RuntimeError(
                "SOLIDTIME_MCP_PASSWORD_HASH is missing or invalid. Generate it with: solidtime-mcp hash-password"
            )
        data_dir = os.environ.get("SOLIDTIME_MCP_DATA_DIR", "").strip()
        extra = os.environ.get("SOLIDTIME_MCP_REDIRECT_URIS", "")
        return cls(
            public_url=public_url,
            password_hash=password_hash,
            data_dir=Path(data_dir).expanduser() if data_dir else Path.home() / ".solidtime-mcp",
            extra_redirect_uris=tuple(u.strip() for u in extra.split(",") if u.strip()),
        )

    def auth_settings(self) -> AuthSettings:
        return AuthSettings(
            issuer_url=self.public_url,
            resource_server_url=self.resource_url,
            service_documentation_url=DOCUMENTATION_URL,
            required_scopes=[SCOPE],
            client_registration_options=ClientRegistrationOptions(
                enabled=True, valid_scopes=[SCOPE], default_scopes=[SCOPE]
            ),
            revocation_options=RevocationOptions(enabled=True),
            validate_token_resource=True,
        )

    def redirect_uri_allowed(self, uri: str) -> bool:
        if uri in CLAUDE_REDIRECT_URIS or uri in self.extra_redirect_uris:
            return True
        parsed = urlparse(uri)
        # Native and CLI clients (Claude Code, MCP Inspector) listen on a loopback port.
        return parsed.scheme == "http" and parsed.hostname in LOOPBACK_HOSTS


# --- Storage -----------------------------------------------------------------


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    client_id TEXT PRIMARY KEY,
    info TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    authorized INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tokens (
    digest TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('access', 'refresh')),
    family TEXT NOT NULL,
    client_id TEXT NOT NULL,
    scopes TEXT NOT NULL,
    resource TEXT,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS tokens_family ON tokens (family);
"""


class OAuthStore:
    """Clients and token digests in SQLite, so restarts do not log clients out."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.executescript(SCHEMA)

    def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        row = self._db.execute("SELECT info FROM clients WHERE client_id = ?", (client_id,)).fetchone()
        return OAuthClientInformationFull.model_validate_json(row[0]) if row else None

    def add_client(self, client: OAuthClientInformationFull, now: int) -> None:
        # Registration is open, so registrations that never led to a login are dropped.
        self._db.execute("DELETE FROM clients WHERE authorized = 0 AND created_at < ?", (now - ABANDONED_CLIENT_AGE,))
        (count,) = self._db.execute("SELECT COUNT(*) FROM clients").fetchone()
        if count >= MAX_CLIENTS:
            raise RegistrationError("invalid_client_metadata", "Too many registered clients.")
        self._db.execute(
            "INSERT INTO clients (client_id, info, created_at) VALUES (?, ?, ?)",
            (client.client_id, client.model_dump_json(), now),
        )

    def mark_authorized(self, client_id: str) -> None:
        self._db.execute("UPDATE clients SET authorized = 1 WHERE client_id = ?", (client_id,))

    def add_token(
        self, token: str, kind: str, family: str, client_id: str, scopes: list[str], resource: str, expires_at: int
    ) -> None:
        self._db.execute(
            "INSERT INTO tokens VALUES (?, ?, ?, ?, ?, ?, ?)",
            (_digest(token), kind, family, client_id, json.dumps(scopes), resource, expires_at),
        )

    def get_token(self, token: str, kind: str, now: int) -> dict | None:
        self._db.execute("DELETE FROM tokens WHERE expires_at < ?", (now,))
        row = self._db.execute(
            "SELECT family, client_id, scopes, resource, expires_at FROM tokens WHERE digest = ? AND kind = ?",
            (_digest(token), kind),
        ).fetchone()
        if row is None:
            return None
        family, client_id, scopes, resource, expires_at = row
        return {
            "family": family,
            "client_id": client_id,
            "scopes": json.loads(scopes),
            "resource": resource,
            "expires_at": expires_at,
        }

    def delete_token(self, token: str) -> None:
        self._db.execute("DELETE FROM tokens WHERE digest = ?", (_digest(token),))

    def revoke_family(self, token: str) -> None:
        self._db.execute(
            "DELETE FROM tokens WHERE family = (SELECT family FROM tokens WHERE digest = ?)", (_digest(token),)
        )


# --- Provider ----------------------------------------------------------------


@dataclass
class _PendingLogin:
    client: OAuthClientInformationFull
    params: AuthorizationParams
    expires_at: float


@dataclass
class OwnerAuthProvider:
    """OAuthAuthorizationServerProvider for a single owner who logs in with a password."""

    config: OAuthConfig
    store: OAuthStore | None = None
    clock: Callable[[], float] = time.time
    _pending: dict[str, _PendingLogin] = field(default_factory=dict)
    _codes: dict[str, AuthorizationCode] = field(default_factory=dict)
    _failures: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.store is None:
            self.store = OAuthStore(self.config.data_dir / "oauth.sqlite3")

    def _now(self) -> float:
        return self.clock()

    # Registration

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return self.store.get_client(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        uris = [str(u) for u in client_info.redirect_uris or []]
        refused = [u for u in uris if not self.config.redirect_uri_allowed(u)]
        if not uris or refused:
            raise RegistrationError(
                "invalid_redirect_uri",
                f"Redirect URI not allowed: {', '.join(refused) or 'none given'}. "
                "Allowed: claude.ai, claude.com, loopback and SOLIDTIME_MCP_REDIRECT_URIS.",
            )
        self.store.add_client(client_info, int(self._now()))

    # Authorization: /authorize sends the browser to the login page

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        if params.resource and params.resource.rstrip("/") != self.config.resource_url:
            raise AuthorizeError("invalid_target", f"This server only issues tokens for {self.config.resource_url}.")
        self._drop_expired()
        request_id = secrets.token_urlsafe(32)
        self._pending[request_id] = _PendingLogin(client, params, self._now() + LOGIN_TTL)
        return f"{self.config.public_url}/login?request={request_id}"

    def _drop_expired(self) -> None:
        now = self._now()
        self._pending = {k: v for k, v in self._pending.items() if v.expires_at > now}
        self._codes = {k: v for k, v in self._codes.items() if v.expires_at > now}
        self._failures = [t for t in self._failures if t > now - FAILURE_WINDOW]

    async def login_page(self, request: Request) -> Response:
        """GET shows who is asking; POST checks the password or denies access."""
        self._drop_expired()
        if request.method == "GET":
            request_id = request.query_params.get("request", "")
            pending = self._pending.get(request_id)
            if pending is None:
                return _page(_expired_html(), 400)
            return _page(_login_html(request_id, pending))

        form = await request.form()
        request_id = str(form.get("request", ""))
        pending = self._pending.get(request_id)
        if pending is None:
            return _page(_expired_html(), 400)
        redirect_uri = str(pending.params.redirect_uri)

        if form.get("action") == "deny":
            del self._pending[request_id]
            denied = construct_redirect_uri(redirect_uri, error="access_denied", state=pending.params.state)
            return RedirectResponse(denied, status_code=303)

        if len(self._failures) >= MAX_FAILURES:
            return _page(_login_html(request_id, pending, "Too many failed attempts. Try again in 15 minutes."), 429)
        password = str(form.get("password", ""))
        if not await anyio.to_thread.run_sync(verify_password, password, self.config.password_hash):
            self._failures.append(self._now())
            return _page(_login_html(request_id, pending, "Wrong password."), 401)

        del self._pending[request_id]
        code = secrets.token_urlsafe(32)
        self._codes[code] = AuthorizationCode(
            code=code,
            scopes=pending.params.scopes or [SCOPE],
            expires_at=self._now() + CODE_TTL,
            client_id=pending.client.client_id,
            code_challenge=pending.params.code_challenge,
            redirect_uri=pending.params.redirect_uri,
            redirect_uri_provided_explicitly=pending.params.redirect_uri_provided_explicitly,
            resource=self.config.resource_url,
            subject=OWNER,
        )
        self.store.mark_authorized(pending.client.client_id)
        return RedirectResponse(
            construct_redirect_uri(redirect_uri, code=code, state=pending.params.state), status_code=303
        )

    # Codes and tokens

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        self._drop_expired()
        code = self._codes.get(authorization_code)
        return code if code and code.client_id == client.client_id else None

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        # Single use: a replayed code no longer loads.
        self._codes.pop(authorization_code.code, None)
        return self._issue(client.client_id, authorization_code.scopes, family=secrets.token_hex(16))

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        row = self.store.get_token(refresh_token, "refresh", int(self._now()))
        if row is None or row["client_id"] != client.client_id:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=row["client_id"],
            scopes=row["scopes"],
            expires_at=row["expires_at"],
            resource=row["resource"],
            subject=OWNER,
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        row = self.store.get_token(refresh_token.token, "refresh", int(self._now()))
        family = row["family"] if row else secrets.token_hex(16)
        # Rotation: the used refresh token stops working.
        self.store.delete_token(refresh_token.token)
        return self._issue(client.client_id, scopes, family=family)

    async def load_access_token(self, token: str) -> AccessToken | None:
        row = self.store.get_token(token, "access", int(self._now()))
        if row is None:
            return None
        return AccessToken(
            token=token,
            client_id=row["client_id"],
            scopes=row["scopes"],
            expires_at=row["expires_at"],
            resource=row["resource"],
            subject=OWNER,
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        self.store.revoke_family(token.token)

    def _issue(self, client_id: str, scopes: list[str], *, family: str) -> OAuthToken:
        now = int(self._now())
        access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        resource = self.config.resource_url
        self.store.add_token(access, "access", family, client_id, scopes, resource, now + ACCESS_TTL)
        self.store.add_token(refresh, "refresh", family, client_id, scopes, resource, now + REFRESH_TTL)
        return OAuthToken(access_token=access, expires_in=ACCESS_TTL, refresh_token=refresh, scope=" ".join(scopes))


# --- Login page --------------------------------------------------------------

SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}

STYLE = """
body { font-family: system-ui, sans-serif; background: #f4f4f5; display: grid; place-items: center;
       min-height: 100vh; margin: 0; color: #18181b; }
main { background: white; padding: 2rem; border-radius: 12px; width: min(22rem, 90vw);
       box-shadow: 0 1px 3px rgba(0,0,0,.1); }
h1 { font-size: 1.2rem; margin: 0 0 1rem; }
p { line-height: 1.4; }
input { width: 100%; box-sizing: border-box; padding: .6rem; font-size: 1rem; margin: .5rem 0 1rem;
        border: 1px solid #d4d4d8; border-radius: 6px; }
.buttons { display: flex; flex-direction: row-reverse; gap: .5rem; }
button { flex: 1; padding: .6rem; font-size: 1rem; border-radius: 6px; border: 1px solid #d4d4d8;
         background: white; cursor: pointer; }
button[value=allow] { background: #18181b; color: white; border-color: #18181b; }
.error { color: #b91c1c; }
"""


def _page(body: str, status: int = 200) -> HTMLResponse:
    document = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Solidtime MCP</title><style>{STYLE}</style></head><body><main>{body}</main></body></html>"
    )
    return HTMLResponse(document, status_code=status, headers=SECURITY_HEADERS)


def _login_html(request_id: str, pending: _PendingLogin, error: str | None = None) -> str:
    name = html.escape(pending.client.client_name or "An application")
    destination = html.escape(urlparse(str(pending.params.redirect_uri)).netloc)
    notice = f'<p class="error">{html.escape(error)}</p>' if error else ""
    return (
        "<h1>Connect to Solidtime</h1>"
        f"<p><strong>{name}</strong> wants to read and record your time. "
        f"You will return to <strong>{destination}</strong>.</p>{notice}"
        '<form method="post" action="login">'
        f'<input type="hidden" name="request" value="{html.escape(request_id)}">'
        '<label for="password">Password</label>'
        '<input id="password" type="password" name="password" autocomplete="current-password" autofocus>'
        # Allow comes first so that pressing Enter in the password field allows; CSS puts it on the right.
        '<div class="buttons"><button name="action" value="allow">Allow</button>'
        '<button name="action" value="deny">Deny</button></div></form>'
    )


def _expired_html() -> str:
    return "<h1>Link expired</h1><p>Start the connection again from your application.</p>"
