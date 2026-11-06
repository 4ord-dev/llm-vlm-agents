"""Read-only clock, calendar, and timestamp helpers."""

import calendar
from datetime import UTC, datetime

from agent_project.consts import (
    CALENDAR_FIRST_WEEKDAY,
    MAX_CALENDAR_YEAR,
    MIN_CALENDAR_YEAR,
    MS_PER_SECOND,
    STATUS_INVALID,
    STATUS_OK,
)
from agent_project.results import ToolObservation, observation


def read_clock() -> ToolObservation:
    """Return local and UTC date, time, and unix timestamps."""
    local = datetime.now().astimezone()
    utc = datetime.now(UTC)
    unix = int(utc.timestamp())
    zone = local.tzname() or local.strftime("%z")
    return observation(
        STATUS_OK,
        (
            f"{local.strftime('%A')} {local.date().isoformat()} "
            f"{local.strftime('%H:%M:%S')} {zone}"
        ),
        date=local.date().isoformat(),
        time=local.strftime("%H:%M:%S"),
        weekday=local.strftime("%A"),
        timezone=zone,
        utc_offset=local.strftime("%z"),
        iso_local=local.isoformat(),
        iso_utc=utc.isoformat(),
        unix=unix,
        unix_ms=unix * MS_PER_SECOND,
        year=local.year,
        month=local.month,
        day=local.day,
    )


def read_calendar(year: int | None = None, month: int | None = None) -> ToolObservation:
    """Return a Monday-first month grid. Defaults to the local month."""
    local = datetime.now().astimezone()
    chosen_year = local.year if year is None else year
    chosen_month = local.month if month is None else month
    if chosen_year < MIN_CALENDAR_YEAR or chosen_year > MAX_CALENDAR_YEAR:
        return observation(
            STATUS_INVALID,
            f"Year must be {MIN_CALENDAR_YEAR} to {MAX_CALENDAR_YEAR}.",
        )
    if chosen_month < 1 or chosen_month > 12:
        return observation(STATUS_INVALID, "Month must be 1 to 12.")
    grid = calendar.TextCalendar(CALENDAR_FIRST_WEEKDAY).formatmonth(
        chosen_year, chosen_month
    )
    return observation(
        STATUS_OK,
        grid.rstrip(),
        year=chosen_year,
        month=chosen_month,
        month_name=calendar.month_name[chosen_month],
        today=local.date().isoformat(),
    )
