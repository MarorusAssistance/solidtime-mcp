"""In-memory fake of the Solidtime API routes the server uses, mounted with respx."""

import itertools
import json
from datetime import UTC, datetime
from typing import Any

import httpx
import respx

BASE = "http://solidtime.test/api/v1"
ORG = "org-1"
MEMBER = "member-1"
USER = "user-1"


class FakeSolidtime:
    def __init__(self, timezone: str = "Europe/Madrid"):
        self.timezone = timezone
        self.projects: list[dict[str, Any]] = []
        self.tasks: list[dict[str, Any]] = []
        self.clients: list[dict[str, Any]] = []
        self.tags: list[dict[str, Any]] = []
        self.entries: list[dict[str, Any]] = []
        self.active: dict[str, Any] | None = None
        self.requests: list[httpx.Request] = []
        self._ids = itertools.count(1)

    # --- Seeding helpers ------------------------------------------------------

    def _id(self, prefix: str) -> str:
        return f"{prefix}-{next(self._ids)}"

    def add_client(self, name: str) -> dict[str, Any]:
        record = {"id": self._id("client"), "name": name, "is_archived": False}
        self.clients.append(record)
        return record

    def add_project(
        self, name: str, *, billable: bool = True, client: dict | None = None, rate: int | None = None
    ) -> dict[str, Any]:
        record = {
            "id": self._id("project"),
            "name": name,
            "is_billable": billable,
            "is_archived": False,
            "client_id": client["id"] if client else None,
            "billable_rate": rate,
        }
        self.projects.append(record)
        return record

    def add_task(self, name: str, project: dict[str, Any]) -> dict[str, Any]:
        record = {"id": self._id("task"), "name": name, "project_id": project["id"], "is_done": False}
        self.tasks.append(record)
        return record

    def add_entry(
        self, start: str, end: str, *, project: dict | None = None, task: dict | None = None, **extra: Any
    ) -> dict[str, Any]:
        entry = {
            "id": self._id("entry"),
            "member_id": MEMBER,
            "user_id": USER,
            "start": start,
            "end": end,
            "description": extra.pop("description", "Work"),
            "project_id": project["id"] if project else None,
            "task_id": task["id"] if task else None,
            "billable": bool(project and project["is_billable"]),
            "tags": extra.pop("tags", []),
            **extra,
        }
        self.entries.append(entry)
        return entry

    def tag_named(self, name: str) -> dict[str, Any] | None:
        return next((t for t in self.tags if t["name"] == name), None)

    # --- Routing -------------------------------------------------------------

    def mount(self, router: respx.MockRouter) -> None:
        router.route(host="solidtime.test").mock(side_effect=self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/api/v1")
        org = f"/organizations/{ORG}"
        if request.headers.get("Authorization") != "Bearer test-token":
            return httpx.Response(401, json={"message": "Unauthenticated."})
        if path == "/users/me":
            return self._ok({"id": USER, "name": "Test", "timezone": self.timezone})
        if path == "/users/me/memberships":
            return self._ok([{"id": MEMBER, "organization": {"id": ORG, "name": "Org"}, "role": "owner"}])
        if path == "/users/me/time-entries/active":
            if self.active is None:
                return httpx.Response(404, json={"message": "Not found"})
            return self._ok(self.active)
        for resource in ("projects", "tasks", "clients", "tags"):
            if path == f"{org}/{resource}":
                if request.method == "POST":
                    return self._create_catalog(resource, json.loads(request.content))
                return self._page(getattr(self, resource))
        if path == f"{org}/time-entries":
            if request.method == "POST":
                return self._create_entry(json.loads(request.content))
            return self._list_entries(request)
        if path == f"{org}/time-entries/aggregate":
            return self._aggregate(request)
        if path.startswith(f"{org}/time-entries/") and request.method == "PUT":
            return self._update_entry(path.rsplit("/", 1)[1], json.loads(request.content))
        if path.startswith(f"{org}/time-entries/") and request.method == "DELETE":
            return self._delete_entry(path.rsplit("/", 1)[1])
        return httpx.Response(404, json={"message": f"Unexpected route {request.method} {path}"})

    @staticmethod
    def _ok(data: Any, status: int = 200) -> httpx.Response:
        return httpx.Response(status, json={"data": data})

    @staticmethod
    def _page(items: list[dict[str, Any]]) -> httpx.Response:
        return httpx.Response(200, json={"data": items, "meta": {"current_page": 1, "last_page": 1}})

    def _create_catalog(self, resource: str, body: dict[str, Any]) -> httpx.Response:
        record = {"id": self._id(resource.rstrip("s")), **body}
        getattr(self, resource).append(record)
        return self._ok(record, 201)

    def _filtered(self, params: httpx.QueryParams) -> list[dict[str, Any]]:
        """Entries matching the filters the API supports; start/end compare the entry start."""
        entries = [e for e in self.entries if e["member_id"] == params.get("member_id")]
        if params.get("start"):
            entries = [e for e in entries if e["start"] >= params["start"]]
        if params.get("end"):
            entries = [e for e in entries if e["start"] <= params["end"]]
        for key, field in (("project_ids[]", "project_id"), ("task_ids[]", "task_id")):
            wanted = params.get_list(key)
            if wanted:
                entries = [e for e in entries if e.get(field) in wanted]
        client_ids = params.get_list("client_ids[]")
        if client_ids:
            by_project = {p["id"]: p.get("client_id") for p in self.projects}
            entries = [e for e in entries if by_project.get(e.get("project_id")) in client_ids]
        tag_ids = params.get_list("tag_ids[]")
        if tag_ids:
            entries = [e for e in entries if set(tag_ids) & set(e["tags"])]
        return entries

    def _list_entries(self, request: httpx.Request) -> httpx.Response:
        entries = sorted(self._filtered(request.url.params), key=lambda e: e["start"], reverse=True)
        limit = int(request.url.params.get("limit", 100))
        return httpx.Response(200, json={"data": entries[:limit], "meta": {"total": len(entries)}})

    @staticmethod
    def _seconds(entry: dict[str, Any]) -> int:
        start = datetime.fromisoformat(entry["start"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(entry["end"].replace("Z", "+00:00")) if entry.get("end") else datetime.now(UTC)
        return int((end - start).total_seconds())

    def _cost(self, entry: dict[str, Any]) -> int:
        project = next((p for p in self.projects if p["id"] == entry.get("project_id")), None)
        rate = (project or {}).get("billable_rate") or 0
        return round(self._seconds(entry) / 3600 * rate) if entry.get("billable") else 0

    def _aggregate(self, request: httpx.Request) -> httpx.Response:
        entries = self._filtered(request.url.params)
        group = request.url.params.get("group")
        clients = {p["id"]: p.get("client_id") for p in self.projects}

        def keys(entry: dict[str, Any]) -> list[str | None]:
            if group == "project":
                return [entry.get("project_id")]
            if group == "task":
                return [entry.get("task_id")]
            if group == "client":
                return [clients.get(entry.get("project_id"))]
            if group == "day":
                return [entry["start"][:10]]
            if group == "tag":
                return list(entry["tags"]) or [None]
            if group == "description":
                return [entry.get("description") or None]
            return []

        grouped: dict[str | None, list[int]] = {}
        for entry in entries:
            for key in keys(entry):
                bucket = grouped.setdefault(key, [0, 0])
                bucket[0] += self._seconds(entry)
                bucket[1] += self._cost(entry)
        any_rate = any(p.get("billable_rate") for p in self.projects)
        data = {
            "seconds": sum(self._seconds(e) for e in entries),
            "cost": sum(self._cost(e) for e in entries) if any_rate else None,
            "grouped_type": group,
            "grouped_data": [
                {
                    "key": k,
                    "seconds": v[0],
                    "cost": v[1] if any_rate else None,
                    "grouped_type": None,
                    "grouped_data": None,
                }
                for k, v in grouped.items()
            ]
            if group
            else None,
        }
        return self._ok(data)

    def _delete_entry(self, entry_id: str) -> httpx.Response:
        entry = next((e for e in self.entries if e["id"] == entry_id), None)
        if entry is None:
            return httpx.Response(404, json={"message": "Not found"})
        self.entries.remove(entry)
        return httpx.Response(204)

    def _create_entry(self, body: dict[str, Any]) -> httpx.Response:
        missing = [k for k in ("member_id", "start", "billable") if k not in body]
        if missing:
            return httpx.Response(422, json={"message": f"Missing {missing}"})
        if body.get("end") is not None and body["end"] < body["start"]:
            return httpx.Response(422, json={"message": "The end field must be a date after or equal to start."})
        entry = {
            "id": self._id("entry"),
            "user_id": USER,
            "tags": [],
            "project_id": None,
            "task_id": None,
            "description": None,
            **body,
        }
        self.entries.append(entry)
        return self._ok(entry, 201)

    def _update_entry(self, entry_id: str, body: dict[str, Any]) -> httpx.Response:
        entry = next((e for e in self.entries if e["id"] == entry_id), None)
        if entry is None:
            return httpx.Response(404, json={"message": "Not found"})
        merged = {**entry, **body}
        if merged.get("end") is not None and merged["end"] < merged["start"]:
            return httpx.Response(422, json={"message": "The end field must be a date after or equal to start."})
        entry.update(body)
        return self._ok(entry)
