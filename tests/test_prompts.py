"""Prompts: the commands users pick, and the steps they give the model."""

import pytest
from mcp import Client

from solidtime_mcp.server import mcp

pytestmark = pytest.mark.anyio


async def text(session, name, **arguments) -> str:
    result = await session.get_prompt(name, {k: str(v) for k, v in arguments.items()})
    return result.messages[0].content.text


async def test_prompts_are_listed_with_their_arguments():
    async with Client(mcp) as client:
        prompts = {p.name: p for p in (await client.list_prompts()).prompts}

    assert set(prompts) == {"weekly_summary", "client_invoice", "review_day"}
    invoice_args = {a.name: a.required for a in prompts["client_invoice"].arguments}
    assert invoice_args == {"client": True, "month": True, "hourly_rate": False}
    assert prompts["weekly_summary"].title == "Weekly summary"


async def test_weekly_summary_defaults_to_this_week():
    async with Client(mcp) as client:
        message = await text(client, "weekly_summary")

    assert "this week" in message
    assert "summarize_time" in message and "get_active_timer" in message


async def test_weekly_summary_of_another_week_gives_exact_dates():
    async with Client(mcp) as client:
        message = await text(client, "weekly_summary", week_of="2026-11-18")

    assert "since=2026-11-16" in message and "until=2026-11-22T23:59" in message


async def test_client_invoice_covers_the_whole_month_by_description():
    async with Client(mcp) as client:
        message = await text(client, "client_invoice", client="ACME", month="2026-02", hourly_rate=40)

    assert "since=2026-02-01" in message and "until=2026-02-28T23:59" in message
    assert "group_by=description" in message and "hourly_rate=40" in message
    assert "do not change any entry" in message


async def test_bad_month_makes_the_model_ask_again():
    async with Client(mcp) as client:
        message = await text(client, "client_invoice", client="ACME", month="noviembre")

    assert "'noviembre' is not a valid date" in message and "2026-11" in message
    assert "summarize_time" not in message


async def test_review_day_asks_before_changing():
    async with Client(mcp) as client:
        message = await text(client, "review_day", day="2026-11-20")

    assert "2026-11-20" in message and "list_time_entries" in message
    assert "only after I confirm" in message
