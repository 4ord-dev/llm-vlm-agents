"""Milestones and demo: run the evidence, read the reports, rehearse scenarios."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    APP_NAME,
    MILESTONE_CANCEL_TEXT,
    MILESTONE_CANCELLED,
    MILESTONE_CONFIRM_PAID,
    MILESTONE_DONE,
    MILESTONE_ESTIMATE_UNKNOWN,
    MILESTONE_FREE_BADGE,
    MILESTONE_LATENCY_UNKNOWN,
    MILESTONE_LOG_MAX_LINES,
    MILESTONE_PAID_BADGE,
    MILESTONE_PASS_BASELINE,
    MILESTONE_REPORT_FILES,
    MILESTONE_REPORTS_TAB,
    MILESTONE_RESULT_COLUMNS,
    MILESTONE_RUN_SCENARIO,
    MILESTONE_RUN_TEXT,
    MILESTONE_RUNS_TAB,
    MILESTONE_SCENARIO_LOCKED,
    MILESTONE_SCENARIOS_TAB,
    MILESTONE_TITLE,
    MILESTONE_TRACE_COLUMNS,
    MILESTONE_TRACE_GLOB,
    MILESTONE_TRACES_TAB,
    RAG_EVIDENCE_DIR_NAME,
    TRACE_RUNS_DIR_NAME,
)
from agent_project.demo import scenarios
from agent_project.gui.suite_runner import SuiteRunner
from agent_project.gui.theme import TOKENS, qss_color, qt_color
from agent_project.milestone_results import (
    ResultRow,
    TraceRow,
    load_result_rows,
    load_trace_rows,
)
from agent_project.milestone_suites import Suite, estimate_cost_usd, suites
from agent_project.rag.index import project_root
from agent_project.settings import AppSettings


def _table(columns: tuple[str, ...]) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(list(columns))
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.verticalHeader().hide()
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setStretchLastSection(True)
    return table


def _fill(table: QTableWidget, rows: list[tuple[str, ...]]) -> None:
    table.setRowCount(len(rows))
    for y, cells in enumerate(rows):
        for x, text in enumerate(cells):
            table.setItem(y, x, QTableWidgetItem(text))


def result_cells(row: ResultRow) -> tuple[str, ...]:
    return (
        row.case,
        row.expected,
        row.got,
        MILESTONE_PASS_BASELINE if row.baseline else ("yes" if row.passed else "no"),
        str(row.tokens),
        f"${row.cost_usd:.4f}",
        _latency_text(row.latency_ms),
    )


def trace_cells(row: TraceRow) -> tuple[str, ...]:
    return (
        row.event,
        row.tool,
        row.status,
        str(row.tokens),
        f"${row.cost_usd:.4f}",
        _latency_text(row.latency_ms),
    )


def _latency_text(latency_ms: int | None) -> str:
    if latency_ms is None:
        return MILESTONE_LATENCY_UNKNOWN
    return f"{latency_ms} ms"


class MilestonesDialog(QDialog):
    """A window beside the app. Scenarios run in the main window, not here."""

    scenario_requested = Signal(str)
    presenter_toggled = Signal()

    def __init__(
        self,
        settings: Callable[[], AppSettings],
        parent: QWidget | None = None,
        root: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} \u00b7 {MILESTONE_TITLE}")
        self.resize(TOKENS.layout.milestones_width, TOKENS.layout.milestones_height)
        self._settings = settings
        self._root = root or project_root()
        self._approved: set[str] = set()
        self._active: Suite | None = None
        self._runner = SuiteRunner(self)
        self._runner.line.connect(self._append_log)
        self._runner.progress.connect(self._progress_set)
        self._runner.finished.connect(self._finished)
        tabs = QTabWidget()
        tabs.addTab(self._runs_page(), MILESTONE_RUNS_TAB)
        tabs.addTab(self._reports_page(), MILESTONE_REPORTS_TAB)
        tabs.addTab(self._traces_page(), MILESTONE_TRACES_TAB)
        tabs.addTab(self._scenarios_page(), MILESTONE_SCENARIOS_TAB)
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        self.tabs = tabs

    # ---- runs -------------------------------------------------------------

    def _runs_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.run_buttons: dict[str, QPushButton] = {}
        for suite in suites():
            row = QHBoxLayout()
            badge = QLabel(MILESTONE_PAID_BADGE if suite.paid else MILESTONE_FREE_BADGE)
            badge.setObjectName("hint")
            button = QPushButton(f"{MILESTONE_RUN_TEXT}  {suite.label}")
            button.clicked.connect(lambda _c=False, item=suite: self.run_suite(item))
            self.run_buttons[suite.id] = button
            row.addWidget(button, 1)
            row.addWidget(badge)
            layout.addLayout(row)
        controls = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.cancel_button = QPushButton(MILESTONE_CANCEL_TEXT)
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._runner.cancel)
        controls.addWidget(self.progress, 1)
        controls.addWidget(self.cancel_button)
        layout.addLayout(controls)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(MILESTONE_LOG_MAX_LINES)
        self.results = _table(MILESTONE_RESULT_COLUMNS)
        layout.addWidget(self.log, 1)
        layout.addWidget(self.results, 2)
        return page

    def confirm_paid(self, suite: Suite) -> bool:
        """Ask once per session before a run that calls a paid model."""
        if suite.id in self._approved:
            return True
        estimate = estimate_cost_usd(suite)
        text = (
            f"${estimate:.3f}" if estimate is not None else MILESTONE_ESTIMATE_UNKNOWN
        )
        answer = QMessageBox.question(
            self,
            APP_NAME,
            MILESTONE_CONFIRM_PAID.format(label=suite.label, estimate=text),
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        self._approved.add(suite.id)
        return True

    def run_suite(self, suite: Suite) -> bool:
        """Start a suite; returns False when another run is going or owner declined."""
        if self._runner.running():
            return False
        if suite.paid and not self.confirm_paid(suite):
            return False
        self._active = suite
        self.log.clear()
        self.progress.setValue(0)
        self.cancel_button.setEnabled(True)
        program, args = suite.command()
        self._runner.start(program, args, self._root)
        return True

    def start_command(self, program: str, args: list[str]) -> None:
        """Run any command through the same log and progress (used by tests)."""
        self._active = None
        self.cancel_button.setEnabled(True)
        self._runner.start(program, args, self._root)

    def _append_log(self, text: str) -> None:
        self.log.appendPlainText(text)

    def _progress_set(self, value: int) -> None:
        self.progress.setValue(value)

    def _finished(self, exit_code: int, cancelled: bool) -> None:
        self.cancel_button.setEnabled(False)
        self.log.appendPlainText(
            MILESTONE_CANCELLED if cancelled else MILESTONE_DONE.format(code=exit_code)
        )
        suite, self._active = self._active, None
        if suite is None or cancelled:
            return
        self.progress.setValue(self.progress.maximum())
        self.show_results(
            load_result_rows(suite.result_kind, self._evidence() / suite.result_file)
        )

    def show_results(self, rows: list[ResultRow]) -> None:
        _fill(self.results, [result_cells(row) for row in rows])
        for y, row in enumerate(rows):
            colour = TOKENS.success if row.passed else TOKENS.danger
            if row.baseline:
                colour = TOKENS.text_muted
            item = self.results.item(y, 3)
            item.setForeground(QColor(qt_color(colour)))

    def _evidence(self) -> Path:
        return self._root / RAG_EVIDENCE_DIR_NAME

    # ---- reports ----------------------------------------------------------

    def _reports_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        self.report_list = QListWidget()
        self.report_list.setMaximumWidth(TOKENS.layout.list_panel_width)
        for name in MILESTONE_REPORT_FILES:
            self.report_list.addItem(name)
        self.report_view = QTextBrowser()
        self.report_view.setOpenExternalLinks(True)
        accent = qss_color(TOKENS.accent)
        self.report_view.document().setDefaultStyleSheet(f"a {{ color: {accent}; }}")
        self.report_list.currentTextChanged.connect(self.open_report)
        layout.addWidget(self.report_list)
        layout.addWidget(self.report_view, 1)
        return page

    def open_report(self, name: str) -> None:
        path = self._root / name
        try:
            self.report_view.setMarkdown(path.read_text(encoding="utf-8"))
        except OSError:
            self.report_view.setPlainText(f"{name}: not found")

    # ---- traces -----------------------------------------------------------

    def _traces_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.trace_combo = QComboBox()
        folder = self._evidence() / TRACE_RUNS_DIR_NAME
        for path in sorted(folder.glob(MILESTONE_TRACE_GLOB)):
            self.trace_combo.addItem(path.name, path)
        self.trace_table = _table(MILESTONE_TRACE_COLUMNS)
        self.trace_combo.currentIndexChanged.connect(self.open_trace)
        layout.addWidget(self.trace_combo)
        layout.addWidget(self.trace_table, 1)
        self.open_trace()
        return page

    def open_trace(self, *_args) -> None:
        path = self.trace_combo.currentData()
        rows = load_trace_rows(path) if path else []
        _fill(self.trace_table, [trace_cells(row) for row in rows])

    # ---- scenarios --------------------------------------------------------

    def _scenarios_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.scenario_buttons: dict[str, QPushButton] = {}
        for item in scenarios():
            row = QHBoxLayout()
            title = QLabel(item.title)
            prompt = QLabel(item.prompt)
            prompt.setObjectName("hint")
            prompt.setWordWrap(True)
            column = QVBoxLayout()
            column.addWidget(title)
            column.addWidget(prompt)
            button = QPushButton(MILESTONE_RUN_SCENARIO)
            button.clicked.connect(
                lambda _c=False, key=item.id: self.scenario_requested.emit(key)
            )
            self.scenario_buttons[item.id] = button
            row.addLayout(column, 1)
            row.addWidget(button)
            layout.addLayout(row)
        layout.addStretch(1)
        return page

    def refresh_scenarios(self) -> None:
        """Lock the scenarios whose device feature is off in Settings."""
        settings = self._settings()
        for item in scenarios():
            button = self.scenario_buttons[item.id]
            locked = item.feature is not None and not getattr(settings, item.feature)
            button.setEnabled(not locked)
            button.setToolTip(MILESTONE_SCENARIO_LOCKED if locked else "")

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self.refresh_scenarios()
        self.tabs.setFocus(Qt.FocusReason.OtherFocusReason)
