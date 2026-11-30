"""Unit tests for name resolution and time conversion."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from solidtime_mcp.resolve import ResolutionError, affine_prefix, normalize, resolve
from solidtime_mcp.timeutil import parse_local, to_api

MADRID = ZoneInfo("Europe/Madrid")


def records(*names):
    return [{"id": str(i), "name": n} for i, n in enumerate(names)]


def test_normalize_ignores_case_accents_and_spaces():
    assert normalize("  Diseño   GRÁFICO ") == "diseno grafico"


@pytest.mark.parametrize("query", ["t42", "T-42", "[T-42]", "[t - 42]"])
def test_affine_ids_are_recognised(query):
    assert affine_prefix(query) == "[t-42]"


def test_plain_words_are_not_affine_ids():
    assert affine_prefix("portada") is None


def test_exact_match_beats_prefix():
    found = resolve("luna", records("Luna", "Luna nueva"), "project")
    assert found["name"] == "Luna"


def test_substring_match_when_nothing_else():
    found = resolve("luna", records("Escala Luna", "Escala Sol"), "project")
    assert found["name"] == "Escala Luna"


def test_affine_id_does_not_match_longer_ids():
    found = resolve("T-4", records("[T-4] Uno", "[T-42] Dos"), "task")
    assert found["name"] == "[T-4] Uno"


def test_ambiguous_names_list_candidates():
    with pytest.raises(ResolutionError, match="Escala Luna, Escala Sol"):
        resolve("escala", records("Escala Luna", "Escala Sol"), "project")


def test_no_records_says_so():
    with pytest.raises(ResolutionError, match="no projects yet"):
        resolve("x", [], "project")


def test_naive_local_time_uses_user_timezone_in_winter_and_summer():
    assert to_api(parse_local("2026-11-28T16:30", MADRID)) == "2026-11-28T15:30:00Z"
    assert to_api(parse_local("2026-07-01T16:30", MADRID)) == "2026-07-01T14:30:00Z"


def test_explicit_offset_is_respected():
    assert to_api(parse_local("2026-11-28T16:30+00:00", MADRID)) == "2026-11-28T16:30:00Z"


def test_api_format_has_no_microseconds():
    assert to_api(datetime(2026, 1, 2, 3, 4, 5, 999, tzinfo=timezone.utc)) == "2026-01-02T03:04:05Z"


def test_invalid_time_explains_the_format():
    with pytest.raises(Exception, match="YYYY-MM-DDTHH:MM"):
        parse_local("mañana", MADRID)
