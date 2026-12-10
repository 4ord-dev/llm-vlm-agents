"""The Usage page: chart buckets, per-call table, period and scope selectors."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QApplication

from agent_project.consts import (
    USAGE_DAY_BUCKETS,
    USAGE_MONTH_BUCKETS,
    USAGE_NO_VALUE,
    USAGE_WEEK_BUCKETS,
)
from agent_project.gui.usage_page import UsagePage
from agent_project.usage_log import UsageRecord, append

RECORD_COUNT = 5
TOTAL_COLUMN = 5
PROMPT_COLUMN = 3


def _write(minutes_ago: int, total: int | None, workspace: str = "") -> None:
    moment = datetime.now().astimezone() - timedelta(minutes=minutes_ago)
    append(
        UsageRecord(
            ts=moment.isoformat(timespec="seconds"),
            provider="local",
            model="m",
            prompt_tokens=total,
            completion_tokens=None,
            total_tokens=total,
            workspace=workspace,
        )
    )


@pytest.fixture
def page(qapp):
    widget = UsagePage()
    yield widget
    widget.deleteLater()
    QApplication.processEvents()


def test_the_table_lists_calls_newest_first(page) -> None:
    for index in range(RECORD_COUNT):
        _write(minutes_ago=RECORD_COUNT - index, total=100 + index)
    page.reload()
    assert page.table.rowCount() == RECORD_COUNT
    assert page.table.item(0, TOTAL_COLUMN).text() == "104"
    assert page.table.item(RECORD_COUNT - 1, TOTAL_COLUMN).text() == "100"


def test_week_is_the_first_period_and_changes_the_bucket_count(page) -> None:
    page.reload()
    assert page._period.currentText() == "Week"
    assert len(page.chart.buckets()) == USAGE_WEEK_BUCKETS
    page._period.setCurrentIndex(0)
    assert len(page.chart.buckets()) == USAGE_DAY_BUCKETS
    page._period.setCurrentIndex(2)
    assert len(page.chart.buckets()) == USAGE_MONTH_BUCKETS


def test_the_scope_filter_changes_the_row_count(qapp) -> None:
    _write(1, 1, "/a")
    _write(2, 2, "/a")
    _write(3, 3, "/b")
    widget = UsagePage(workspace_of=lambda: "/a")
    widget.reload()
    assert widget.table.rowCount() == 2
    widget._scope.setCurrentIndex(1)
    assert widget.table.rowCount() == 3
    widget.deleteLater()


def test_an_empty_file_shows_the_hint_and_no_rows(page) -> None:
    page.reload()
    assert page.table.rowCount() == 0
    assert page.chart.is_empty()


def test_missing_tokens_render_as_a_dash(page) -> None:
    _write(1, None)
    page.reload()
    assert page.table.item(0, PROMPT_COLUMN).text() == USAGE_NO_VALUE
    assert page.table.item(0, TOTAL_COLUMN).text() == USAGE_NO_VALUE


def test_the_table_follows_the_selected_window(page) -> None:
    _write(minutes_ago=5, total=1)
    _write(minutes_ago=60 * 24 * 3, total=2)
    _write(minutes_ago=60 * 24 * 40, total=3)
    page.reload()
    assert page.table.rowCount() == 2
    page._period.setCurrentIndex(0)
    assert page.table.rowCount() == 1
    page._period.setCurrentIndex(2)
    assert page.table.rowCount() == 2
