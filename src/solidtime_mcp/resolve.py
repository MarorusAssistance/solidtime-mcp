"""Resolve approximate project and task names to Solidtime records.

Matching ignores case, accents and extra spaces. A query that looks like an AFFiNE task
ID (t42, T-42, [T-42]) matches the task whose name starts with "[T-42]". Otherwise the
first non-empty tier wins: exact name, then prefix, then substring.
"""

import difflib
import re
import unicodedata
from collections.abc import Callable, Sequence
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

MAX_CANDIDATES = 5
AFFINE_ID = re.compile(r"^\[?\s*t\s*-?\s*(\d+)\s*\]?$", re.IGNORECASE)

Record = dict[str, Any]


class ResolutionError(ToolError):
    """A name matched no record or more than one."""


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(without_accents.casefold().split())


def affine_prefix(query: str) -> str | None:
    """Normalized "[t-42]" prefix if the query is an AFFiNE task ID, else None."""
    match = AFFINE_ID.match(query.strip())
    return f"[t-{match.group(1)}]" if match else None


def candidates(query: str, records: Sequence[Record]) -> list[Record]:
    wanted = normalize(query)
    if not wanted:
        return []
    prefix = affine_prefix(query)
    if prefix is not None:
        return [r for r in records if normalize(r["name"]).startswith(prefix)]
    names = [(normalize(r["name"]), r) for r in records]
    tiers: tuple[Callable[[str], bool], ...] = (
        lambda name: name == wanted,
        lambda name: name.startswith(wanted),
        lambda name: wanted in name,
    )
    for matches_tier in tiers:
        found = [r for name, r in names if matches_tier(name)]
        if found:
            return found
    return []


def resolve(
    query: str,
    records: Sequence[Record],
    kind: str,
    label: Callable[[Record], str] = lambda r: r["name"],
) -> Record:
    """Return the single record matching ``query`` or raise ResolutionError with candidates."""
    found = candidates(query, records)
    if len(found) == 1:
        return found[0]
    if found:
        names = ", ".join(label(r) for r in found[:MAX_CANDIDATES])
        raise ResolutionError(
            f"'{query}' matches several {kind}s: {names}. Ask the user which one they mean."
        )
    by_name = {normalize(r["name"]): r for r in records}
    close = difflib.get_close_matches(normalize(query), list(by_name), n=MAX_CANDIDATES, cutoff=0.4)
    if close:
        hint = "Closest: " + ", ".join(label(by_name[n]) for n in close) + "."
    elif records:
        hint = "Existing: " + ", ".join(label(r) for r in records[:MAX_CANDIDATES]) + "."
    else:
        hint = f"There are no {kind}s yet."
    raise ResolutionError(f"No {kind} matches '{query}'. {hint} Ask the user if unsure.")
