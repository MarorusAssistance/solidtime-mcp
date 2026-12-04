"""Finding and creating projects, tasks and clients by name."""

import difflib
import zlib
from dataclasses import dataclass
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError

from .client import SolidtimeClient
from .resolve import candidates, normalize, resolve
from .tracking import Tracker

MAX_MATCHES = 15
# Solidtime requires a color for every project; pick one deterministically from the name.
PROJECT_COLORS = ("#ef5350", "#ec407a", "#ab47bc", "#5c6bc0", "#29b6f6", "#26a69a", "#9ccc65", "#ffa726", "#8d6e63")

Kind = Literal["project", "task", "client"]
Record = dict[str, Any]


@dataclass
class CatalogItem:
    kind: str
    name: str
    project: str | None
    client: str | None
    billable: bool | None
    done: bool | None


@dataclass
class SearchOutcome:
    matches: list[CatalogItem]
    total: int


@dataclass
class CreateOutcome:
    item: CatalogItem
    created: bool


class Catalog:
    def __init__(self, client: SolidtimeClient, tracker: Tracker):
        self._client = client
        self._tracker = tracker

    async def _records(self, refresh: bool = False) -> tuple[list[Record], list[Record], list[Record]]:
        projects = await self._client.catalog("projects", refresh=refresh)
        tasks = await self._client.catalog("tasks", refresh=refresh)
        clients = await self._client.catalog("clients", refresh=refresh)
        return projects, tasks, clients

    async def _item(self, kind: str, record: Record) -> CatalogItem:
        projects, _, clients = await self._records()
        project_names = {p["id"]: p for p in projects}
        client_names = {c["id"]: c["name"] for c in clients}
        if kind == "project":
            return CatalogItem(
                kind="project",
                name=record["name"],
                project=None,
                client=client_names.get(record.get("client_id") or ""),
                billable=record.get("is_billable"),
                done=record.get("is_archived"),
            )
        if kind == "task":
            project = project_names.get(record["project_id"]) or {}
            return CatalogItem(
                kind="task",
                name=record["name"],
                project=project.get("name"),
                client=client_names.get(project.get("client_id") or ""),
                billable=project.get("is_billable"),
                done=record.get("is_done"),
            )
        return CatalogItem(
            kind="client", name=record["name"], project=None, client=None, billable=None, done=record.get("is_archived")
        )

    async def find(
        self, query: str | None, kind: Literal["project", "task", "client", "any"], include_done: bool
    ) -> SearchOutcome:
        projects, tasks, clients = await self._records()
        active_project_ids = {p["id"] for p in projects if not p.get("is_archived")}
        groups: list[tuple[str, list[Record]]] = []
        if kind in ("project", "any"):
            groups.append(("project", [p for p in projects if include_done or not p.get("is_archived")]))
        if kind in ("task", "any"):
            groups.append(
                (
                    "task",
                    [
                        t
                        for t in tasks
                        if include_done or (not t.get("is_done") and t["project_id"] in active_project_ids)
                    ],
                )
            )
        if kind in ("client", "any"):
            groups.append(("client", [c for c in clients if include_done or not c.get("is_archived")]))

        found: list[tuple[str, Record]] = []
        if query and query.strip():
            for group_kind, records in groups:
                found += [(group_kind, r) for r in candidates(query, records)]
            if not found:
                wanted = normalize(query)
                for group_kind, records in groups:
                    by_name = {normalize(r["name"]): r for r in records}
                    close = difflib.get_close_matches(wanted, list(by_name), n=MAX_MATCHES, cutoff=0.5)
                    found += [(group_kind, by_name[n]) for n in close]
        else:
            for group_kind, records in groups:
                found += [(group_kind, r) for r in sorted(records, key=lambda r: normalize(r["name"]))]

        matches = [await self._item(k, r) for k, r in found[:MAX_MATCHES]]
        return SearchOutcome(matches=matches, total=len(found))

    async def create(
        self,
        kind: Literal["project", "task"],
        name: str,
        project: str | None = None,
        client: str | None = None,
        billable: bool | None = None,
    ) -> CreateOutcome:
        name = " ".join(name.split())
        if not name:
            raise ToolError("name must not be empty.")
        wanted = normalize(name)

        if kind == "task":
            if not project:
                raise ToolError("project is required to create a task. Pass the project name.")
            project_record, _ = await self._tracker.resolve_names(project, None)
            assert project_record is not None
            _, tasks, _ = await self._records(refresh=True)
            existing = next(
                (t for t in tasks if t["project_id"] == project_record["id"] and normalize(t["name"]) == wanted),
                None,
            )
            if existing:
                return CreateOutcome(item=await self._item("task", existing), created=False)
            task = await self._client.create_catalog_item("tasks", {"name": name, "project_id": project_record["id"]})
            return CreateOutcome(item=await self._item("task", task), created=True)

        projects, _, clients = await self._records(refresh=True)
        existing = next(
            (p for p in projects if not p.get("is_archived") and normalize(p["name"]) == wanted),
            None,
        )
        if existing:
            return CreateOutcome(item=await self._item("project", existing), created=False)
        client_record = resolve(client, [c for c in clients if not c.get("is_archived")], "client") if client else None
        color = PROJECT_COLORS[zlib.crc32(wanted.encode()) % len(PROJECT_COLORS)]
        created = await self._client.create_catalog_item(
            "projects",
            {
                "name": name,
                "color": color,
                "is_billable": billable if billable is not None else client_record is not None,
                "client_id": client_record["id"] if client_record else None,
            },
        )
        return CreateOutcome(item=await self._item("project", created), created=True)
