import json

from agent_project.consts import (
    MS_PER_SECOND,
    STATUS_INVALID,
    STATUS_OK,
    TOOL_READ_CALENDAR,
    TOOL_READ_CLOCK,
)
from agent_project.tools import execute_tool


def _payload(observation) -> dict:
    return json.loads(observation.text)


def test_read_clock_has_date_time_and_timestamps(store) -> None:
    result = execute_tool(store, TOOL_READ_CLOCK, {})
    payload = _payload(result)
    assert payload["status"] == STATUS_OK
    assert payload["date"]
    assert payload["time"]
    assert payload["iso_utc"]
    assert payload["iso_local"]
    assert isinstance(payload["unix"], int)
    assert payload["unix_ms"] == payload["unix"] * MS_PER_SECOND


def test_read_calendar_month_grid(store) -> None:
    result = execute_tool(
        store, TOOL_READ_CALENDAR, {"year": 2026, "month": 11}
    )
    payload = _payload(result)
    assert payload["status"] == STATUS_OK
    assert payload["month"] == 11
    assert payload["year"] == 2026
    assert "November" in payload["message"]
    assert "Mo" in payload["message"]


def test_read_calendar_rejects_bad_month(store) -> None:
    result = execute_tool(store, TOOL_READ_CALENDAR, {"year": 2026, "month": 13})
    assert result.text.startswith("Tool error:") or _payload(result)[
        "status"
    ] == STATUS_INVALID
