"""Cliente HTTP mínimo para la API de Solidtime.

Rutas sacadas de routes/api.php del repo oficial (NO del openapi.json de la raíz,
que está desactualizado). Spec completa en tu instancia: <base_url>/docs/api.json
"""

from typing import Any

import httpx

from .config import Settings


class SolidtimeError(Exception):
    """Error de la API traducido a un mensaje útil para el agente."""


class SolidtimeClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None):
        self._settings = settings
        self._http = http or httpx.AsyncClient(
            base_url=f"{settings.base_url}/api/v1",
            headers={
                "Authorization": f"Bearer {settings.api_token}",
                "Accept": "application/json",
            },
            timeout=15.0,
        )
        self._organization_id = settings.organization_id

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _get(self, path: str, **params: Any) -> httpx.Response:
        response = await self._http.get(path, params=params or None)
        if response.status_code == 401:
            raise SolidtimeError("Token no válido o caducado (401). Revisa SOLIDTIME_API_TOKEN.")
        return response

    # --- Usuario y organización -------------------------------------------

    async def me(self) -> dict[str, Any]:
        response = await self._get("/users/me")
        response.raise_for_status()
        return response.json()["data"]

    async def organization_id(self) -> str:
        """Organización configurada o, si no hay, la primera del usuario."""
        if self._organization_id is None:
            response = await self._get("/users/me/memberships")
            response.raise_for_status()
            memberships = response.json()["data"]
            if not memberships:
                raise SolidtimeError("El usuario no pertenece a ninguna organización.")
            self._organization_id = memberships[0]["organization"]["id"]
        return self._organization_id

    # --- Time entries -------------------------------------------------------

    async def active_time_entry(self) -> dict[str, Any] | None:
        """Devuelve el temporizador en marcha o None si no hay ninguno."""
        response = await self._get("/users/me/time-entries/active")
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()["data"]

    # TODO: start_timer / stop_timer
    #   POST /organizations/{org}/time-entries   (sin "end" => queda activo)
    #   PUT  /organizations/{org}/time-entries/{id} con "end" para pararlo
