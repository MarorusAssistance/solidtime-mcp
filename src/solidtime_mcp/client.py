"""Minimal HTTP client for the Solidtime API.

Routes taken from routes/api.php in the official repo (NOT from the root openapi.json,
which is outdated). Full spec exported from the local instance: docs/solidtime-api.json
"""

from dataclasses import dataclass
from time import monotonic
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from .config import Settings

CATALOG_TTL_SECONDS = 300
CATALOG_RESOURCES = ("projects", "tasks", "clients", "tags")


class SolidtimeError(ToolError):
    """API error translated into a message the agent can act on.

    It subclasses ToolError so the MCP SDK passes the message to the model; any other
    exception reaches the client only as a generic "Error executing tool".
    """


@dataclass(frozen=True)
class UserContext:
    organization_id: str
    member_id: str
    timezone: ZoneInfo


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
        self._context: UserContext | None = None
        self._catalog: dict[str, tuple[float, list[dict[str, Any]]]] = {}

    async def aclose(self) -> None:
        await self._http.aclose()

    # --- HTTP helpers --------------------------------------------------------

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            response = await self._http.request(method, path, params=params, json=json)
        except httpx.HTTPError as exc:
            raise SolidtimeError(
                f"Could not reach Solidtime at {self._settings.base_url} ({exc.__class__.__name__}). "
                "Check that it is running."
            ) from exc
        if response.status_code == 401:
            raise SolidtimeError("Invalid or expired token (401). Check SOLIDTIME_API_TOKEN.")
        return response

    @staticmethod
    def _json(response: httpx.Response) -> dict[str, Any]:
        if response.is_success:
            return response.json() if response.content else {}
        try:
            message = response.json().get("message") or response.text
        except ValueError:
            message = response.text
        raise SolidtimeError(f"Solidtime rejected the request ({response.status_code}): {message}")

    async def _get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._json(await self._request("GET", path, params=params))

    # --- User and organization ---------------------------------------------

    async def me(self) -> dict[str, Any]:
        return (await self._get_json("/users/me"))["data"]

    async def context(self) -> UserContext:
        """Organization, member and timezone of the user, resolved once and cached."""
        if self._context is None:
            memberships = (await self._get_json("/users/me/memberships"))["data"]
            if not memberships:
                raise SolidtimeError("The user does not belong to any organization.")
            wanted = self._settings.organization_id
            if wanted is None:
                membership = memberships[0]
            else:
                membership = next((m for m in memberships if m["organization"]["id"] == wanted), None)
                if membership is None:
                    raise SolidtimeError("SOLIDTIME_ORGANIZATION_ID does not match any organization of the user.")
            me = await self.me()
            try:
                timezone = ZoneInfo(me.get("timezone") or "UTC")
            except ZoneInfoNotFoundError:
                timezone = ZoneInfo("UTC")
            self._context = UserContext(
                organization_id=membership["organization"]["id"],
                member_id=membership["id"],
                timezone=timezone,
            )
        return self._context

    async def organization_id(self) -> str:
        """Configured organization or, if none, the user's first one."""
        return (await self.context()).organization_id

    # --- Catalog: projects, tasks, clients, tags ----------------------------

    async def catalog(self, resource: str, *, refresh: bool = False) -> list[dict[str, Any]]:
        """All records of a catalog resource, cached for a few minutes."""
        if resource not in CATALOG_RESOURCES:
            raise ValueError(f"Unknown catalog resource: {resource}")
        cached = self._catalog.get(resource)
        if cached and not refresh and monotonic() - cached[0] < CATALOG_TTL_SECONDS:
            return cached[1]

        org = await self.organization_id()
        extra: dict[str, Any] = {}
        if resource in ("projects", "clients"):
            extra["archived"] = "all"
        elif resource == "tasks":
            extra["done"] = "all"

        items: list[dict[str, Any]] = []
        page = 1
        while True:
            body = await self._get_json(f"/organizations/{org}/{resource}", {**extra, "page": page})
            items.extend(body["data"])
            if page >= body.get("meta", {}).get("last_page", page):
                break
            page += 1
        self._catalog[resource] = (monotonic(), items)
        return items

    async def create_catalog_item(self, resource: str, data: dict[str, Any]) -> dict[str, Any]:
        """Create a project, task, client or tag and add it to the cached catalog."""
        org = await self.organization_id()
        response = await self._request("POST", f"/organizations/{org}/{resource}", json=data)
        item = self._json(response)["data"]
        cached = self._catalog.get(resource)
        if cached:
            cached[1].append(item)
        return item

    async def create_tag(self, name: str) -> dict[str, Any]:
        return await self.create_catalog_item("tags", {"name": name})

    # --- Time entries -------------------------------------------------------

    async def active_time_entry(self) -> dict[str, Any] | None:
        """Return the timer running in Solidtime, or None if there is none."""
        response = await self._request("GET", "/users/me/time-entries/active")
        if response.status_code == 404:
            return None
        return self._json(response)["data"]

    async def time_entries(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        """Time entries of the user's member, filtered by the given query params."""
        return (await self.time_entries_page(params))[0]

    async def time_entries_page(self, params: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
        """Time entries of the user's member and the total count before the limit."""
        ctx = await self.context()
        body = await self._get_json(
            f"/organizations/{ctx.organization_id}/time-entries",
            {"member_id": ctx.member_id, **params},
        )
        return body["data"], body.get("meta", {}).get("total", len(body["data"]))

    async def create_time_entry(self, data: dict[str, Any]) -> dict[str, Any]:
        ctx = await self.context()
        response = await self._request(
            "POST",
            f"/organizations/{ctx.organization_id}/time-entries",
            json={"member_id": ctx.member_id, **data},
        )
        return self._json(response)["data"]

    async def update_time_entry(self, entry_id: str, data: dict[str, Any]) -> dict[str, Any]:
        org = await self.organization_id()
        response = await self._request("PUT", f"/organizations/{org}/time-entries/{entry_id}", json=data)
        if response.status_code == 404:
            raise SolidtimeError(f"No time entry with id '{entry_id}'. Use list_time_entries to find it.")
        return self._json(response)["data"]

    async def delete_time_entry(self, entry_id: str) -> bool:
        """Delete an entry; False if it did not exist, so repeating the call is safe."""
        org = await self.organization_id()
        response = await self._request("DELETE", f"/organizations/{org}/time-entries/{entry_id}")
        if response.status_code == 404:
            return False
        self._json(response)
        return True

    async def aggregate(self, params: dict[str, Any]) -> dict[str, Any]:
        """Aggregated seconds and cost of the user's entries, optionally grouped."""
        ctx = await self.context()
        body = await self._get_json(
            f"/organizations/{ctx.organization_id}/time-entries/aggregate",
            {"member_id": ctx.member_id, **params},
        )
        return body["data"]
