"""Group usage records into rolling chart windows and table rows."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict, dataclass
from datetime import datetime, time, timedelta
from typing import Literal

from agent_project.consts import (
    USAGE_AXIS_FLOOR,
    USAGE_AXIS_MANTISSAS,
    USAGE_CSV_FIELDS,
    USAGE_DAY_BUCKETS,
    USAGE_EXTRA_FIELDS,
    USAGE_MONTH_BUCKETS,
    USAGE_TABLE_LIMIT,
    USAGE_WEEK_BUCKETS,
)
from agent_project.usage_log import UsageRecord, total_of

Period = Literal["day", "week", "month"]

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
_HOUR = timedelta(hours=1)
_DAY = timedelta(days=1)


@dataclass(frozen=True)
class Bucket:
    """One bar: a clock hour (Day) or a local date (Week, Month)."""

    start: datetime
    label: str
    tokens: int
    calls: int
    title: str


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


def window_start(period: Period, now: datetime) -> datetime:
    """Start of the first bar: 24 hours, 7 days or 30 days ending at `now`."""
    local = _as_local(now)
    if period == "day":
        hour = local.replace(minute=0, second=0, microsecond=0)
        return hour - _HOUR * (_COUNTS[period] - 1)
    first_day = local.date() - _DAY * (_COUNTS[period] - 1)
    return datetime.combine(first_day, time()).astimezone()


def in_window(
    records: list[UsageRecord], period: Period, now: datetime
) -> list[UsageRecord]:
    """Records from the window start up to `now`; later or earlier ones are dropped."""
    start = window_start(period, now)
    end = _as_local(now)
    kept: list[UsageRecord] = []
    for record in records:
        moment = _parse(record.ts)
        if moment is not None and start <= _as_local(moment) <= end:
            kept.append(record)
    return kept


def bucket(
    records: list[UsageRecord], period: Period, *, now: datetime
) -> list[Bucket]:
    """The rolling window as bars, including empty ones, oldest first."""
    count = _COUNTS[period]
    first = window_start(period, now)
    end = _as_local(now)
    totals = [0] * count
    calls = [0] * count
    for record in records:
        moment = _parse(record.ts)
        if moment is None:
            continue
        local = _as_local(moment)
        index = _index_of(local, first, period)
        if 0 <= index < count and local <= end:
            totals[index] += total_of(record)
            calls[index] += 1
    return [
        _bucket(first, period, index, totals[index], calls[index])
        for index in range(count)
    ]


def table_rows(records: list[UsageRecord], limit: int = USAGE_TABLE_LIMIT) -> list[Row]:
    """Newest calls first, capped at `limit`."""
    ordered = sorted(records, key=_sort_key, reverse=True)[:limit]
    return [_row(record) for record in ordered]


def export_csv(records: list[UsageRecord]) -> str:
    """Header plus one row per record. Missing values are empty cells."""
    fields = _export_fields(records)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(fields)
    for record in records:
        data = asdict(record)
        writer.writerow(["" if data[name] is None else data[name] for name in fields])
    return buffer.getvalue()


def export_json(records: list[UsageRecord]) -> str:
    """A JSON list of objects. Missing values are null; ts is the stored string."""
    fields = _export_fields(records)
    rows = [{name: asdict(record)[name] for name in fields} for record in records]
    return json.dumps(rows, ensure_ascii=False, indent=2)


def _export_fields(records: list[UsageRecord]) -> tuple[str, ...]:
    extras = tuple(
        name
        for name in USAGE_EXTRA_FIELDS
        if any(asdict(record)[name] not in (None, "") for record in records)
    )
    return (*USAGE_CSV_FIELDS, *extras)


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


def _index_of(moment: datetime, first: datetime, period: Period) -> int:
    if period == "day":
        return int((moment - first) // _HOUR)
    return (moment.date() - first.date()).days


def _bucket(
    first: datetime, period: Period, index: int, tokens: int, calls: int
) -> Bucket:
    if period == "day":
        start = first + _HOUR * index
        label = f"{start:%H}:00"
        title = f"{label}\u2013{start + _HOUR:%H}:00"
        return Bucket(start, label, tokens, calls, title)
    day = first.date() + _DAY * index
    label = f"{_MONTHS[day.month - 1]} {day.day}"
    return Bucket(
        datetime.combine(day, time()).astimezone(), label, tokens, calls, label
    )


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
    return moment.astimezone()
