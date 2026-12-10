"""Buckets and table rows for a fixed clock, so the axis does not depend on today."""

from __future__ import annotations

import time
from datetime import UTC, date, datetime

import pytest

from agent_project.consts import (
    USAGE_DAY_BUCKETS,
    USAGE_MONTH_BUCKETS,
    USAGE_WEEK_BUCKETS,
)
from agent_project.usage_log import UsageRecord
from agent_project.usage_stats import bucket, filter_records, nice_ceiling, table_rows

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


def test_sunday_and_monday_fall_in_different_weeks(utc_zone) -> None:
    records = [
        _at(datetime(2026, 12, 6, 23, 0, tzinfo=UTC), SUNDAY_TOKENS),
        _at(datetime(2026, 12, 7, 0, 30, tzinfo=UTC), MONDAY_TOKENS),
        _at(datetime(2020, 1, 1, tzinfo=UTC), SUNDAY_TOKENS),
    ]
    buckets = bucket(records, "week", now=NOW)
    by_label = {item.label: item for item in buckets}
    assert len(buckets) == USAGE_WEEK_BUCKETS
    assert by_label["Nov 30"].tokens == SUNDAY_TOKENS
    assert by_label["Nov 30"].calls == 1
    assert by_label["Dec 7"].tokens == MONDAY_TOKENS
    assert sum(item.tokens for item in buckets) == SUNDAY_TOKENS + MONDAY_TOKENS


def test_month_boundary_and_year_change(utc_zone) -> None:
    now = datetime(2026, 2, 15, 12, tzinfo=UTC)
    records = [
        _at(datetime(2026, 1, 31, 23, 0, tzinfo=UTC), SUNDAY_TOKENS),
        _at(datetime(2026, 2, 1, 0, 30, tzinfo=UTC), MONDAY_TOKENS),
    ]
    buckets = bucket(records, "month", now=now)
    by_start = {item.start: item for item in buckets}
    assert buckets[0].start == date(2025, 3, 1)
    assert buckets[0].label == "Mar '25"
    assert by_start[date(2025, 12, 1)].label == "Dec '25"
    assert by_start[date(2026, 1, 1)].label == "Jan '26"
    assert by_start[date(2026, 1, 1)].tokens == SUNDAY_TOKENS
    assert by_start[date(2026, 2, 1)].label == "Feb"
    assert by_start[date(2026, 2, 1)].tokens == MONDAY_TOKENS


def test_empty_input_returns_a_full_zero_axis(utc_zone) -> None:
    days = bucket([], "day", now=NOW)
    assert len(days) == USAGE_DAY_BUCKETS
    assert days[-1].label == "Wed 9"
    assert all(item.tokens == 0 and item.calls == 0 for item in days)
    assert len(bucket([], "week", now=NOW)) == USAGE_WEEK_BUCKETS
    assert len(bucket([], "month", now=NOW)) == USAGE_MONTH_BUCKETS


def test_a_day_just_outside_the_window_is_ignored(utc_zone) -> None:
    now = datetime(2026, 12, 9, 12, tzinfo=UTC)
    inside = _at(datetime(2026, 11, 26, 1, tzinfo=UTC), SUNDAY_TOKENS)
    outside = _at(datetime(2026, 11, 25, 23, tzinfo=UTC), MONDAY_TOKENS)
    buckets = bucket([inside, outside], "day", now=now)
    assert buckets[0].start == date(2026, 11, 26)
    assert buckets[0].label == "Thu 26"
    assert buckets[0].tokens == SUNDAY_TOKENS
    assert sum(item.tokens for item in buckets) == SUNDAY_TOKENS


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
    assert buckets[-1].tokens == 0
    assert buckets[-1].calls == 1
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
