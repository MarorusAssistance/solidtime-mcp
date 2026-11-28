"""Configuración leída de variables de entorno."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# .env en la raíz del proyecto; las variables ya definidas (p. ej. en .mcp.json) tienen prioridad.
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
                "Falta SOLIDTIME_API_TOKEN. Créalo en Solidtime > Settings > API."
            )
        return cls(
            base_url=os.environ.get("SOLIDTIME_BASE_URL", "http://localhost:8000").rstrip("/"),
            api_token=token,
            organization_id=os.environ.get("SOLIDTIME_ORGANIZATION_ID", "").strip() or None,
        )
