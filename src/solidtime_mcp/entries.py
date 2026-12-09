"""Past work: log, list, correct, delete and summarize time entries."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError

from .client import SolidtimeClient
from .resolve import resolve
from .timeutil import from_api, parse_local, to_api, to_local_iso, utcnow
from .tracking import AGENT_TAG_PREFIX, FUTURE_TOLERANCE, BlockView, Tracker, agent_tag_name

LIST_MAX = 50
MAX_GROUPS = 30
# The API filters entries by start time only, so look this far back for entries that overlap.
OVERLAP_LOOKBACK = timedelta(days=1)

GroupBy = Literal["project", "task", "client", "day", "agent", "description"]
GROUP_TO_API = {
    "project": "project",
    "task": "task",
    "client": "client",
    "day": "day",
    "agent": "tag",
    "description": "description",
}


@dataclass
class LogOutcome:
    entry: BlockView
    overlapping_entries: list[BlockView]


@dataclass
class ListOutcome:
    entries: list[BlockView]
    total: int
    truncated: bool


@dataclass
class SummaryGroup:
    name: str
    minutes: int
    hours: float
    amount: float | None


@dataclass
class SummaryOutcome:
    since: str | None
    until: str
    group_by: str
    total_minutes: int
    total_hours: float
    amount_total: float | None
    rate_source: str
    groups: list[SummaryGroup]


class Entries:
    def __init__(self, client: SolidtimeClient, tracker: Tracker):
        self._client = client
        self._tracker = tracker

    def _not_future(self, moment: datetime, now: datetime, label: str, tz: Any) -> None:
        if moment > now + FUTURE_TOLERANCE:
            raise ToolError(
                f"{label} {to_local_iso(moment, tz)} is in the future. Current local time is "
                f"{to_local_iso(now, tz)}. Use start_timer for work that is still going on."
            )

    # --- log_time ------------------------------------------------------------

    async def log(
        self,
        description: str,
        start: str,
        end: str | None = None,
        minutes: int | None = None,
        project: str | None = None,
        task: str | None = None,
        agent: str | None = None,
    ) -> LogOutcome:
        ctx = await self._client.context()
        now = utcnow()
        description = description.strip()
        if not description:
            raise ToolError("description must not be empty: describe the work in a few words.")
        if (end is None) == (minutes is None):
            raise ToolError("Pass either end or minutes, exactly one of them.")
        start_at = parse_local(start, ctx.timezone)
        if minutes is not None:
            if minutes <= 0:
                raise ToolError("minutes must be greater than 0.")
            end_at = start_at + timedelta(minutes=minutes)
        else:
            assert end is not None
            end_at = parse_local(end, ctx.timezone)
        if end_at <= start_at:
            raise ToolError(
                f"end {to_local_iso(end_at, ctx.timezone)} must be after start {to_local_iso(start_at, ctx.timezone)}."
            )
        self._not_future(end_at, now, "end", ctx.timezone)

        project_record, task_record = await self._tracker.resolve_names(project, task)
        tags = []
        if agent:
            agent_id = await self._tracker.tag_id(agent_tag_name(agent), create=True)
            tags.append(agent_id)

        candidates = await self._client.time_entries(
            {"start": to_api(start_at - OVERLAP_LOOKBACK), "end": to_api(end_at), "limit": 500}
        )
        overlapping = [
            e
            for e in candidates
            if from_api(e["start"]) < end_at and (from_api(e["end"]) if e.get("end") else now) > start_at
        ]
        created = await self._client.create_time_entry(
            {
                "start": to_api(start_at),
                "end": to_api(end_at),
                "description": description,
                "project_id": project_record["id"] if project_record else None,
                "task_id": task_record["id"] if task_record else None,
                "billable": bool(project_record and project_record.get("is_billable")),
                "tags": tags,
            }
        )
        return LogOutcome(
            entry=await self._tracker.view(created),
            overlapping_entries=[await self._tracker.view(e) for e in overlapping],
        )

    # --- list_time_entries ---------------------------------------------------

    async def list_entries(
        self,
        since: str,
        until: str | None = None,
        project: str | None = None,
        task: str | None = None,
        limit: int = 20,
    ) -> ListOutcome:
        ctx = await self._client.context()
        since_at = parse_local(since, ctx.timezone)
        until_at = parse_local(until, ctx.timezone) if until else utcnow()
        if until_at < since_at:
            raise ToolError("until must be after since.")
        limit = max(1, min(limit, LIST_MAX))
        project_record, task_record = await self._tracker.resolve_names(project, task)
        params: dict[str, Any] = {"start": to_api(since_at), "end": to_api(until_at), "limit": limit}
        if project_record:
            params["project_ids[]"] = [project_record["id"]]
        if task_record:
            params["task_ids[]"] = [task_record["id"]]
        entries, total = await self._client.time_entries_page(params)
        entries = sorted(entries, key=lambda e: e["start"], reverse=True)
        return ListOutcome(
            entries=[await self._tracker.view(e) for e in entries],
            total=total,
            truncated=total > len(entries),
        )

    # --- update_time_entry / delete_time_entry -------------------------------

    async def update(
        self,
        entry_id: str,
        description: str | None = None,
        project: str | None = None,
        task: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> BlockView:
        if all(v is None for v in (description, project, task, start, end)):
            raise ToolError("Nothing to change: pass at least one of description, project, task, start or end.")
        ctx = await self._client.context()
        now = utcnow()
        data: dict[str, Any] = {}
        if description is not None:
            if not description.strip():
                raise ToolError("description must not be empty.")
            data["description"] = description.strip()
        if project or task:
            project_record, task_record = await self._tracker.resolve_names(project, task)
            assert project_record is not None
            data["project_id"] = project_record["id"]
            data["task_id"] = task_record["id"] if task_record else None
            data["billable"] = bool(project_record.get("is_billable"))
        if start is not None:
            start_at = parse_local(start, ctx.timezone)
            self._not_future(start_at, now, "start", ctx.timezone)
            data["start"] = to_api(start_at)
        if end is not None:
            end_at = parse_local(end, ctx.timezone)
            self._not_future(end_at, now, "end", ctx.timezone)
            data["end"] = to_api(end_at)
        updated = await self._client.update_time_entry(entry_id, data)
        return await self._tracker.view(updated)

    async def delete(self, entry_id: str) -> bool:
        return await self._client.delete_time_entry(entry_id)

    # --- summarize_time ------------------------------------------------------

    async def summarize(
        self,
        since: str | None = None,
        until: str | None = None,
        group_by: GroupBy = "project",
        project: str | None = None,
        task: str | None = None,
        client: str | None = None,
        agent: str | None = None,
        hourly_rate: float | None = None,
    ) -> SummaryOutcome:
        ctx = await self._client.context()
        now = utcnow()
        filtered = any((project, task, client, agent))
        if since:
            since_at: datetime | None = parse_local(since, ctx.timezone)
        elif filtered:
            since_at = None
        else:
            today = now.astimezone(ctx.timezone)
            since_at = (today - timedelta(days=today.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        until_at = parse_local(until, ctx.timezone) if until else now
        if since_at is not None and until_at < since_at:
            raise ToolError("until must be after since.")
        if hourly_rate is not None and hourly_rate < 0:
            raise ToolError("hourly_rate must not be negative.")

        params: dict[str, Any] = {"group": GROUP_TO_API[group_by], "end": to_api(until_at)}
        if since_at is not None:
            params["start"] = to_api(since_at)
        project_record, task_record = await self._tracker.resolve_names(project, task)
        if project_record:
            params["project_ids[]"] = [project_record["id"]]
        if task_record:
            params["task_ids[]"] = [task_record["id"]]
        if client:
            clients = [c for c in await self._client.catalog("clients", refresh=True) if not c.get("is_archived")]
            params["client_ids[]"] = [resolve(client, clients, "client")["id"]]
        if agent:
            agent_id = await self._tracker.tag_id(agent_tag_name(agent), create=False)
            if agent_id is None:
                raise ToolError(f"Agent '{agent.strip()}' has not tracked any time yet.")
            params["tag_ids[]"] = [agent_id]

        data = await self._client.aggregate(params)
        names = await self._group_names(group_by)
        raw: list[tuple[str, int, int | None]] = []
        for group in data.get("grouped_data") or []:
            key = group.get("key")
            if group_by == "agent" and key is not None and key not in names:
                continue  # internal tags such as the open-block marker
            raw.append((self._group_name(group_by, key, names), group["seconds"], group.get("cost")))
        if group_by == "day":
            raw.sort(key=lambda g: g[0])
        else:
            raw.sort(key=lambda g: g[1], reverse=True)
        if len(raw) > MAX_GROUPS:
            rest = raw[MAX_GROUPS - 1 :]
            costs = [c for _, _, c in rest if c is not None]
            raw = raw[: MAX_GROUPS - 1] + [("Other", sum(s for _, s, _ in rest), sum(costs) if costs else None)]

        total_seconds = int(data.get("seconds") or 0)
        total_cost = data.get("cost")
        if hourly_rate is not None:
            rate_source = "parameter"
        elif total_cost:
            rate_source = "solidtime"
        else:
            rate_source = "none"

        def amount(seconds: int, cost: int | None) -> float | None:
            if rate_source == "parameter":
                assert hourly_rate is not None
                return round(seconds / 3600 * hourly_rate, 2)
            if rate_source == "solidtime":
                return round((cost or 0) / 100, 2)
            return None

        return SummaryOutcome(
            since=to_local_iso(since_at, ctx.timezone) if since_at else None,
            until=to_local_iso(until_at, ctx.timezone),
            group_by=group_by,
            total_minutes=total_seconds // 60,
            total_hours=round(total_seconds / 3600, 2),
            amount_total=amount(total_seconds, total_cost),
            rate_source=rate_source,
            groups=[
                SummaryGroup(name=n, minutes=s // 60, hours=round(s / 3600, 2), amount=amount(s, c)) for n, s, c in raw
            ],
        )

    async def _group_names(self, group_by: str) -> dict[str, str]:
        if group_by in ("project", "task", "client"):
            records = await self._client.catalog(f"{group_by}s")
            return {r["id"]: r["name"] for r in records}
        if group_by == "agent":
            tags = await self._client.catalog("tags", refresh=True)
            return {t["id"]: t["name"][len(AGENT_TAG_PREFIX) :] for t in tags if t["name"].startswith(AGENT_TAG_PREFIX)}
        return {}

    @staticmethod
    def _group_name(group_by: str, key: str | None, names: dict[str, str]) -> str:
        if not key:
            return "(no agent)" if group_by == "agent" else f"(no {group_by})"
        if group_by == "day":
            return key[:10]
        return names.get(key, key)
