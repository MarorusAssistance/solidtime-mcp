"""Settings read from environment variables."""

import os
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.transport_security import TransportSecuritySettings

# .env at the project root; variables already set (e.g. in .mcp.json) take precedence.
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_token: str
    organization_id: str | None

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        token = os.environ.get("SOLIDTIME_API_TOKEN", "").strip()
        if not token:
            raise RuntimeError("SOLIDTIME_API_TOKEN is missing. Create an API token in your Solidtime profile.")
        return cls(
            base_url=os.environ.get("SOLIDTIME_BASE_URL", "http://localhost:8000").rstrip("/"),
            api_token=token,
            organization_id=os.environ.get("SOLIDTIME_ORGANIZATION_ID", "").strip() or None,
        )


# Always accepted, whatever the bind address: requests forwarded from the machine itself.
LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")


@dataclass(frozen=True)
class HttpSettings:
    """Streamable HTTP transport. Inside a container the host must be 0.0.0.0."""

    host: str
    port: int
    allowed_hosts: tuple[str, ...]

    @classmethod
    def from_env(cls) -> "HttpSettings":
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        raw_port = os.environ.get("SOLIDTIME_MCP_PORT", "").strip() or "3001"
        try:
            port = int(raw_port)
        except ValueError:
            raise RuntimeError(f"SOLIDTIME_MCP_PORT must be a port number, got '{raw_port}'.") from None
        extra = os.environ.get("SOLIDTIME_MCP_ALLOWED_HOSTS", "")
        return cls(
            host=os.environ.get("SOLIDTIME_MCP_HOST", "").strip() or "127.0.0.1",
            port=port,
            allowed_hosts=tuple(h.strip() for h in extra.split(",") if h.strip()),
        )

    def with_public_host(self, public_host: str | None) -> "HttpSettings":
        """Allow the OAuth public host; refuse non-local hosts when there is no authentication."""
        if public_host is None:
            if self.allowed_hosts:
                raise RuntimeError(
                    "SOLIDTIME_MCP_ALLOWED_HOSTS opens the server beyond this machine. Set "
                    "SOLIDTIME_MCP_PUBLIC_URL and SOLIDTIME_MCP_PASSWORD_HASH so it asks for a login first."
                )
            return self
        return replace(self, allowed_hosts=(*self.allowed_hosts, public_host))

    def transport_security(self) -> TransportSecuritySettings:
        """DNS rebinding protection that stays on when binding to every interface.

        The SDK only enables it for loopback addresses, so the server builds it itself.
        """
        hosts = [*LOCAL_HOSTS, *self.allowed_hosts]
        # "name" matches a Host header without port, "name:*" one with any port.
        host_patterns = [p for h in hosts for p in (h, f"{h}:*")]
        return TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=host_patterns,
            allowed_origins=[f"{scheme}://{p}" for p in host_patterns for scheme in ("http", "https")],
        )
