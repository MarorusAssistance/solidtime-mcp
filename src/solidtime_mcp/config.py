"""Settings read from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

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
            raise RuntimeError(
                "SOLIDTIME_API_TOKEN is missing. Create an API token in your Solidtime profile."
            )
        return cls(
            base_url=os.environ.get("SOLIDTIME_BASE_URL", "http://localhost:8000").rstrip("/"),
            api_token=token,
            organization_id=os.environ.get("SOLIDTIME_ORGANIZATION_ID", "").strip() or None,
        )
