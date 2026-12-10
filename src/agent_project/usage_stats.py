"""Group usage records into chart buckets and table rows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from agent_project.consts import (
    MONTH_START_DAY,
    MONTHS_PER_YEAR,
    USAGE_AXIS_FLOOR,
    USAGE_AXIS_MANTISSAS,
    USAGE_DAY_BUCKETS,
    USAGE_MONTH_BUCKETS,
    USAGE_TABLE_LIMIT,
    USAGE_WEEK_BUCKETS,
    YEAR_SHORT_MOD,
)
from agent_project.usage_log import UsageRecord, total_of

Period = Literal["day", "week", "month"]

_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
_COUNTS = {
    "day": USAGE_DAY_BUCKETS,
    "week": USAGE_WEEK_BUCKETS,
    "month": USAGE_MONTH_BUCKETS,
}


@dataclass(frozen=True)
class Bucket:
    """One bar: a day, a Monday, or the first of a month."""

    start: date
    label: str
    tokens: int
    calls: int


@dataclass(frozen=True)
class Row:
    """One table line. Token cells stay None when the call had no usage."""

    when: str
    provider: str
    model: str
    prompt: int | None
    completion: int | None
    total: int | None


def filter_records(
    records: list[UsageRecord], workspace: str | None
) -> list[UsageRecord]:
    """None keeps every workspace. Any other value keeps that path only."""
    if workspace is None:
        return list(records)
    return [record for record in records if record.workspace == workspace]


def bucket(
    records: list[UsageRecord],
    period: Period,
    *,
    now: datetime,
    count: int | None = None,
) -> list[Bucket]:
    """The recent window, including empty bars, oldest first. `now` is the clock."""
    today = _as_local(now).date()
    width = _COUNTS[period] if count is None else count
    starts = _starts(today, period, width)
    totals = dict.fromkeys(starts, 0)
    calls = dict.fromkeys(starts, 0)
    for record in records:
        start = _bucket_start(_local_date(record.ts), period)
        if start not in totals:
            continue
        totals[start] += total_of(record)
        calls[start] += 1
    labels = _labels(starts, period, today.year)
    return [
        Bucket(start, label, totals[start], calls[start])
        for start, label in zip(starts, labels, strict=True)
    ]


def table_rows(records: list[UsageRecord], limit: int = USAGE_TABLE_LIMIT) -> list[Row]:
    """Newest calls first, capped at `limit`."""
    ordered = sorted(records, key=_sort_key, reverse=True)[:limit]
    return [_row(record) for record in ordered]


def nice_ceiling(value: int) -> int:
    """Round a chart axis up to 1, 2 or 5 times a power of ten. 0 becomes the floor."""
    if value <= 0:
        return USAGE_AXIS_FLOOR
    decade = USAGE_AXIS_MANTISSAS[-1]
    base = 1
    while base * decade < value:
        base *= decade
    for mantissa in USAGE_AXIS_MANTISSAS:
        ceiling = mantissa * base
        if ceiling >= value:
            return ceiling
    return base * decade


def _starts(today: date, period: Period, count: int) -> list[date]:
    if period == "day":
        first = today - timedelta(days=count - 1)
        return [first + timedelta(days=offset) for offset in range(count)]
    if period == "week":
        monday = today - timedelta(days=today.weekday())
        first = monday - timedelta(weeks=count - 1)
        return [first + timedelta(weeks=offset) for offset in range(count)]
    first_index = _month_index(today) - (count - 1)
    return [_month_date(first_index + offset) for offset in range(count)]


def _month_index(day: date) -> int:
    return day.year * MONTHS_PER_YEAR + (day.month - MONTH_START_DAY)


def _month_date(index: int) -> date:
    return date(
        index // MONTHS_PER_YEAR,
        index % MONTHS_PER_YEAR + MONTH_START_DAY,
        MONTH_START_DAY,
    )


def _labels(starts: list[date], period: Period, now_year: int) -> list[str]:
    if period == "day":
        return [f"{_WEEKDAYS[start.weekday()]} {start.day}" for start in starts]
    if period == "week":
        return [
            f"{_MONTHS[start.month - MONTH_START_DAY]} {start.day}" for start in starts
        ]
    labels: list[str] = []
    previous: int | None = None
    for start in starts:
        labels.append(_month_label(start, now_year, previous))
        previous = start.year
    return labels


def _month_label(start: date, now_year: int, previous_year: int | None) -> str:
    name = _MONTHS[start.month - MONTH_START_DAY]
    year_changed = previous_year is not None and start.year != previous_year
    if year_changed or start.year != now_year:
        short = start.year % YEAR_SHORT_MOD
        return f"{name} '{short:02d}"
    return name


def _bucket_start(day: date | None, period: Period) -> date | None:
    if day is None:
        return None
    if period == "day":
        return day
    if period == "week":
        return day - timedelta(days=day.weekday())
    return date(day.year, day.month, MONTH_START_DAY)


def _local_date(ts: str) -> date | None:
    parsed = _parse(ts)
    if parsed is None:
        return None
    return _as_local(parsed).date()


def _row(record: UsageRecord) -> Row:
    return Row(
        when=_when(record.ts),
        provider=record.provider,
        model=record.model,
        prompt=record.prompt_tokens,
        completion=record.completion_tokens,
        total=record.total_tokens,
    )


def _when(ts: str) -> str:
    parsed = _parse(ts)
    if parsed is None:
        return ts
    return _as_local(parsed).strftime("%Y-%m-%d %H:%M")


def _sort_key(record: UsageRecord) -> float:
    parsed = _parse(record.ts)
    if parsed is None:
        return 0.0
    return _as_local(parsed).timestamp()


def _parse(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


def _as_local(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment
    return moment.astimezone()
