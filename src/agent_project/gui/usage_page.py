"""The Usage page: tokens per day/week/month and one table row per model call."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    GUI_MENU_USAGE,
    USAGE_COLUMNS,
    USAGE_MODEL_COLUMN,
    USAGE_NO_VALUE,
    USAGE_PERIOD_DEFAULT,
    USAGE_PERIOD_LABELS,
    USAGE_PERIODS,
    USAGE_SCOPE_ALL,
    USAGE_SCOPE_WORKSPACE,
    USAGE_TABLE_LIMIT,
)
from agent_project.gui.theme import TOKENS
from agent_project.gui.usage_chart import UsageChart
from agent_project.usage_log import UsageRecord, read_all
from agent_project.usage_stats import (
    Period,
    Row,
    bucket,
    filter_records,
    in_window,
    table_rows,
)


class UsagePage(QWidget):
    """Replaces the chat while open. `reload()` re-reads the usage file."""

    period_changed = Signal(str)

    def __init__(self, workspace_of: Callable[[], str] = lambda: "") -> None:
        super().__init__()
        self._workspace_of = workspace_of
        self._shown: list[UsageRecord] = []
        title = QLabel(GUI_MENU_USAGE)
        title.setObjectName("page-title")
        self._period = QComboBox()
        for period in USAGE_PERIODS:
            self._period.addItem(USAGE_PERIOD_LABELS[period], period)
        self._period.setCurrentIndex(USAGE_PERIODS.index(USAGE_PERIOD_DEFAULT))
        self._scope = QComboBox()
        self._scope.addItem(USAGE_SCOPE_WORKSPACE)
        self._scope.addItem(USAGE_SCOPE_ALL)
        self._scope.setCurrentIndex(0 if workspace_of() else 1)
        self.chart = UsageChart()
        self.table = _build_table()
        top = QHBoxLayout()
        top.addWidget(title, 1)
        top.addWidget(self._scope)
        top.addWidget(self._period)
        margin = TOKENS.spacing.lg
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(margin, margin, margin, margin)
        self._layout.setSpacing(TOKENS.spacing.lg)
        self._layout.addLayout(top)
        self._layout.addWidget(_card(self.chart))
        self._layout.addWidget(_card(self.table), 1)
        self._period.currentIndexChanged.connect(self._period_picked)
        self._scope.currentIndexChanged.connect(lambda _i: self.reload())

    def set_top_inset(self, top: int) -> None:
        """Keep the title clear of the window's top bar."""
        margin = TOKENS.spacing.lg
        self._layout.setContentsMargins(margin, top + margin, margin, margin)

    def shown_records(self) -> list[UsageRecord]:
        """The calls the chart and table show now (workspace scope plus window)."""
        return list(self._shown)

    def period(self) -> Period:
        return self._period.currentData()

    def set_period(self, period: str) -> None:
        """Pick a period without announcing it (used when restoring the window)."""
        if period not in USAGE_PERIODS:
            return
        self._period.blockSignals(True)
        self._period.setCurrentIndex(USAGE_PERIODS.index(period))
        self._period.blockSignals(False)

    def reload(self) -> None:
        """Read the file, aggregate, repaint."""
        records = read_all()
        workspace = (
            None
            if self._scope.currentText() == USAGE_SCOPE_ALL
            else self._workspace_of()
        )
        now = datetime.now().astimezone()
        records = in_window(filter_records(records, workspace), self.period(), now)
        self._shown = records
        self.chart.set_buckets(bucket(records, self.period(), now=now))
        self._fill(table_rows(records, USAGE_TABLE_LIMIT))

    def _period_picked(self, _index: int) -> None:
        self.period_changed.emit(self.period())
        self.reload()

    def _fill(self, rows: list[Row]) -> None:
        self.table.setRowCount(len(rows))
        for y, row in enumerate(rows):
            cells = (
                row.when,
                row.provider,
                row.model,
                row.prompt,
                row.completion,
                row.total,
            )
            for x, value in enumerate(cells):
                self.table.setItem(y, x, _cell(value, x > USAGE_MODEL_COLUMN))


def _cell(value: str | int | None, numeric: bool) -> QTableWidgetItem:
    if value is None:
        text = USAGE_NO_VALUE
    elif isinstance(value, int):
        text = f"{value:,}"
    else:
        text = value
    item = QTableWidgetItem(text)
    if numeric:
        item.setTextAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
    return item


def _build_table() -> QTableWidget:
    table = QTableWidget(0, len(USAGE_COLUMNS))
    table.setHorizontalHeaderLabels(list(USAGE_COLUMNS))
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
    table.setAlternatingRowColors(True)
    table.verticalHeader().hide()
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(USAGE_MODEL_COLUMN, QHeaderView.ResizeMode.Stretch)
    return table


def _card(content: QWidget) -> QFrame:
    card = QFrame()
    card.setObjectName("bubble-in")
    layout = QVBoxLayout(card)
    margin = TOKENS.spacing.sm
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.addWidget(content)
    return card
