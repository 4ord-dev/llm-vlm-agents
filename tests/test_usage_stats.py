"""Buckets and table rows for a fixed clock, so the axis does not depend on today."""

from __future__ import annotations

import csv
import io
import json
import time
from datetime import UTC, datetime, timedelta

import pytest

from agent_project.consts import (
    USAGE_DAY_BUCKETS,
    USAGE_MONTH_BUCKETS,
    USAGE_WEEK_BUCKETS,
)
from agent_project.usage_log import UsageRecord
from agent_project.usage_stats import (
    bucket,
    export_csv,
    export_json,
    filter_records,
    in_window,
    nice_ceiling,
    table_rows,
)

NOW = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
TABLE_LIMIT = 2
SUNDAY_TOKENS = 4
MONDAY_TOKENS = 9


@pytest.fixture
def utc_zone(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    time.tzset()


def _at(moment: datetime, tokens: int | None = 1, workspace: str = "") -> UsageRecord:
    return UsageRecord(
        ts=moment.isoformat(timespec="seconds"),
        provider="local",
        model="m",
        prompt_tokens=tokens,
        completion_tokens=None,
        total_tokens=tokens,
        workspace=workspace,
    )


def test_bucket_counts_are_24_7_and_30(utc_zone) -> None:
    assert len(bucket([], "day", now=NOW)) == USAGE_DAY_BUCKETS == 24
    assert len(bucket([], "week", now=NOW)) == USAGE_WEEK_BUCKETS == 7
    assert len(bucket([], "month", now=NOW)) == USAGE_MONTH_BUCKETS == 30


def test_day_bars_are_clock_hours_ending_with_the_current_one(utc_zone) -> None:
    now = datetime(2026, 12, 10, 15, 40, tzinfo=UTC)
    inside = _at(datetime(2026, 12, 10, 14, 59, tzinfo=UTC), SUNDAY_TOKENS)
    current = _at(datetime(2026, 12, 10, 15, 5, tzinfo=UTC), MONDAY_TOKENS)
    too_old = _at(datetime(2026, 12, 9, 15, 10, tzinfo=UTC), MONDAY_TOKENS)
    future = _at(datetime(2026, 12, 10, 15, 50, tzinfo=UTC), MONDAY_TOKENS)
    buckets = bucket([inside, current, too_old, future], "day", now=now)
    assert buckets[-1].start.hour == 15 and buckets[-1].label == "15:00"
    assert buckets[-1].tokens == MONDAY_TOKENS
    assert buckets[-2].label == "14:00" and buckets[-2].tokens == SUNDAY_TOKENS
    assert buckets[0].label == "16:00"
    assert buckets[-1].title == "15:00\u201316:00"
    assert sum(item.tokens for item in buckets) == SUNDAY_TOKENS + MONDAY_TOKENS


def test_a_call_24h_30m_ago_is_outside_the_day_window(utc_zone) -> None:
    now = datetime(2026, 12, 10, 15, 40, tzinfo=UTC)
    old = _at(now - timedelta(hours=24, minutes=30))
    assert in_window([old], "day", now) == []
    assert sum(item.calls for item in bucket([old], "day", now=now)) == 0


def test_week_window_edges_use_local_dates(utc_zone) -> None:
    now = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    last = _at(datetime(2026, 12, 10, 1, 0, tzinfo=UTC), SUNDAY_TOKENS)
    first = _at(datetime(2026, 12, 4, 0, 30, tzinfo=UTC), MONDAY_TOKENS)
    before = _at(datetime(2026, 12, 3, 23, 30, tzinfo=UTC), MONDAY_TOKENS)
    week = bucket([last, first, before], "week", now=now)
    assert week[-1].label == "Dec 10" and week[-1].tokens == SUNDAY_TOKENS
    assert week[0].label == "Dec 4" and week[0].tokens == MONDAY_TOKENS
    month = bucket([last, first, before], "month", now=now)
    assert month[-1].label == "Dec 10"
    assert month[0].label == "Nov 11"
    assert sum(item.tokens for item in month) == SUNDAY_TOKENS + 2 * MONDAY_TOKENS


def test_empty_input_returns_a_full_zero_axis(utc_zone) -> None:
    for period in ("day", "week", "month"):
        assert all(
            item.tokens == 0 and item.calls == 0 for item in bucket([], period, now=NOW)
        )


def test_workspace_filter_keeps_one_path_or_all() -> None:
    records = [
        _at(NOW, workspace="/a"),
        _at(NOW, workspace="/b"),
    ]
    assert len(filter_records(records, None)) == 2
    assert [record.workspace for record in filter_records(records, "/a")] == ["/a"]
    assert filter_records(records, "/missing") == []


def test_missing_tokens_are_zero_in_buckets_and_none_in_rows(utc_zone) -> None:
    record = UsageRecord(
        ts=datetime(2026, 12, 9, 14, 3, tzinfo=UTC).isoformat(timespec="seconds"),
        provider="local",
        model="m",
        prompt_tokens=None,
        completion_tokens=None,
        total_tokens=None,
        workspace="",
    )
    buckets = bucket([record], "day", now=NOW)
    assert buckets[-2].tokens == 0
    assert buckets[-2].calls == 1
    row = table_rows([record])[0]
    assert row.when == "2026-12-09 14:03"
    assert row.prompt is None
    assert row.completion is None
    assert row.total is None


def test_table_rows_are_newest_first_and_honour_the_limit(utc_zone) -> None:
    records = [
        _at(datetime(2026, 12, 9, 14, 1, tzinfo=UTC)),
        _at(datetime(2026, 12, 9, 14, 3, tzinfo=UTC)),
        _at(datetime(2026, 12, 9, 14, 2, tzinfo=UTC)),
    ]
    rows = table_rows(records, limit=TABLE_LIMIT)
    assert [row.when for row in rows] == ["2026-12-09 14:03", "2026-12-09 14:02"]


@pytest.mark.parametrize(
    ("value", "ceiling"),
    [(0, 10), (7, 10), (11, 20), (480, 500), (1_234_567, 2_000_000)],
)
def test_nice_ceiling(value: int, ceiling: int) -> None:
    assert nice_ceiling(value) == ceiling


def _plain(tokens: int | None) -> UsageRecord:
    return UsageRecord(
        ts="2026-12-09T14:03:00+00:00",
        provider="local",
        model="m",
        prompt_tokens=tokens,
        completion_tokens=None,
        total_tokens=tokens,
        workspace="/w",
    )


def test_export_csv_has_a_header_and_empty_cells_for_none() -> None:
    rows = list(csv.reader(io.StringIO(export_csv([_plain(7), _plain(None)]))))
    assert rows[0][:3] == ["ts", "provider", "model"]
    assert len(rows) == 3
    assert rows[1][3] == "7"
    assert rows[2][3] == "" and rows[2][5] == ""


def test_export_json_is_a_list_of_objects_with_null_for_none() -> None:
    data = json.loads(export_json([_plain(7), _plain(None)]))
    assert len(data) == 2
    assert data[0]["ts"] == "2026-12-09T14:03:00+00:00"
    assert data[1]["total_tokens"] is None
    assert "upstream" not in data[0]
