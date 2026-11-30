"""Conversion between the user's local time and the UTC format the Solidtime API expects."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from mcp.server.mcpserver.exceptions import ToolError

API_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def parse_local(value: str, tz: ZoneInfo) -> datetime:
    """Parse an ISO 8601 date or datetime; values without a timezone are local time in ``tz``."""
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ToolError(
            f"Invalid time '{value}'. Use local time as YYYY-MM-DDTHH:MM, for example 2026-11-28T16:30."
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed


def to_api(moment: datetime) -> str:
    """Format a timezone-aware datetime as the UTC string the API accepts."""
    return moment.astimezone(timezone.utc).strftime(API_FORMAT)


def from_api(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def to_local_iso(moment: datetime, tz: ZoneInfo) -> str:
    return moment.astimezone(tz).isoformat(timespec="seconds")


def minutes_between(start: datetime, end: datetime) -> int:
    return max(0, int((end - start).total_seconds() // 60))
