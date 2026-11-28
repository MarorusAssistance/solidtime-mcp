"""Minimal HTTP client for the Solidtime API.

Routes taken from routes/api.php in the official repo (NOT from the root openapi.json,
which is outdated). Full spec on your instance: <base_url>/docs/api.json
"""

from typing import Any

import httpx

from .config import Settings


class SolidtimeError(Exception):
    """API error translated into a message the agent can act on."""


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
            raise SolidtimeError("Invalid or expired token (401). Check SOLIDTIME_API_TOKEN.")
        return response

    # --- User and organization --------------------------------------------

    async def me(self) -> dict[str, Any]:
        response = await self._get("/users/me")
        response.raise_for_status()
        return response.json()["data"]

    async def organization_id(self) -> str:
        """Configured organization or, if none, the user's first one."""
        if self._organization_id is None:
            response = await self._get("/users/me/memberships")
            response.raise_for_status()
            memberships = response.json()["data"]
            if not memberships:
                raise SolidtimeError("The user does not belong to any organization.")
            self._organization_id = memberships[0]["organization"]["id"]
        return self._organization_id

    # --- Time entries -------------------------------------------------------

    async def active_time_entry(self) -> dict[str, Any] | None:
        """Return the running timer, or None if there is none."""
        response = await self._get("/users/me/time-entries/active")
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()["data"]

    # TODO: start_timer / stop_timer
    #   POST /organizations/{org}/time-entries   (no "end" => stays active)
    #   PUT  /organizations/{org}/time-entries/{id} with "end" to stop it
