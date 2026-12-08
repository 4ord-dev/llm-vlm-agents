"""The "Print request" card: preview, options, Cancel and Allow this time."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    GUI_PRINT_ALLOW,
    GUI_PRINT_CANCEL,
    GUI_PRINT_CANCELLED,
    GUI_PRINT_COPIES,
    GUI_PRINT_COUNTDOWN,
    GUI_PRINT_NO_PREVIEW,
    GUI_PRINT_PAGES,
    GUI_PRINT_PAPER,
    GUI_PRINT_PRINTER,
    GUI_PRINT_THUMB_PX,
    GUI_PRINT_TICK_MS,
    GUI_PRINT_TITLE,
    GUI_PRINT_ZOOM_PX,
)
from agent_project.gui.theme import TOKENS
from agent_project.printing.constants import COPIES_MAX, COPIES_MIN, PAPERS
from agent_project.printing.printers import Printer
from agent_project.printing.spool import PrintJob


class _Clickable(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self.clicked.emit()
        super().mousePressEvent(event)


class PrintCard(QFrame):
    """Shows what will be printed. Nothing is sent until the owner allows it."""

    decided = Signal(bool)

    def __init__(
        self, job: PrintJob, printers: list[Printer], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.job = job
        self._countdown = 0
        self.setObjectName("print-card")
        layout = QVBoxLayout(self)
        margin = TOKENS.spacing.md
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(TOKENS.spacing.sm)
        heading = QLabel(f"{GUI_PRINT_TITLE} \u00b7 {job.title}")
        heading.setObjectName("section-title")
        layout.addWidget(heading)
        body = QHBoxLayout()
        body.setSpacing(margin)
        self.thumbnail = _Clickable()
        self.thumbnail.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pixmap = QPixmap(str(job.preview_path)) if job.preview_path else QPixmap()
        if self._pixmap.isNull():
            self.thumbnail.setText(GUI_PRINT_NO_PREVIEW)
        else:
            self.thumbnail.setPixmap(
                self._pixmap.scaledToWidth(
                    GUI_PRINT_THUMB_PX, Qt.TransformationMode.SmoothTransformation
                )
            )
            self.thumbnail.clicked.connect(self._zoom)
        body.addWidget(self.thumbnail)
        form = QFormLayout()
        self.pages_label = QLabel(GUI_PRINT_PAGES.format(pages=job.pages))
        form.addRow(self.pages_label)
        self.printer_box = QComboBox()
        for printer in printers:
            self.printer_box.addItem(printer.display_name, printer.name)
        self.printer_box.setCurrentIndex(max(self.printer_box.findData(job.printer), 0))
        form.addRow(GUI_PRINT_PRINTER, self.printer_box)
        self.copies_box = QSpinBox()
        self.copies_box.setRange(COPIES_MIN, COPIES_MAX)
        self.copies_box.setValue(job.copies)
        form.addRow(GUI_PRINT_COPIES, self.copies_box)
        self.paper_box = QComboBox()
        self.paper_box.addItems(PAPERS)
        self.paper_box.setCurrentText(job.paper)
        form.addRow(GUI_PRINT_PAPER, self.paper_box)
        body.addLayout(form, 1)
        layout.addLayout(body)
        self.status = QLabel()
        self.status.setObjectName("hint")
        self.status.hide()
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_button = QPushButton(GUI_PRINT_CANCEL)
        self.allow_button = QPushButton(GUI_PRINT_ALLOW)
        self.cancel_button.clicked.connect(self.cancel)
        self.allow_button.clicked.connect(self.allow)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.allow_button)
        layout.addLayout(buttons)
        self._timer = QTimer(self)
        self._timer.setInterval(GUI_PRINT_TICK_MS)
        self._timer.timeout.connect(self._tick)

    def _zoom(self) -> None:
        dialog = QDialog(self)
        box = QVBoxLayout(dialog)
        big = QLabel()
        big.setPixmap(
            self._pixmap.scaledToWidth(
                GUI_PRINT_ZOOM_PX, Qt.TransformationMode.SmoothTransformation
            )
        )
        box.addWidget(big)
        dialog.exec()

    def _lock(self) -> None:
        self._timer.stop()
        for widget in (
            self.printer_box,
            self.copies_box,
            self.paper_box,
            self.cancel_button,
            self.allow_button,
        ):
            widget.setEnabled(False)

    def _show_status(self, text: str) -> None:
        self.status.setText(text)
        self.status.show()

    def allow(self) -> None:
        """Take the options as shown, then let the agent's call go through."""
        if not self.allow_button.isEnabled():
            return
        self.job.printer = str(self.printer_box.currentData() or self.job.printer)
        self.job.copies = self.copies_box.value()
        self.job.paper = self.paper_box.currentText()
        self._lock()
        self.decided.emit(True)

    def cancel(self) -> None:
        if not self.cancel_button.isEnabled():
            return
        self._lock()
        self._show_status(GUI_PRINT_CANCELLED)
        self.decided.emit(False)

    def start_countdown(self, seconds: int) -> None:
        """Allow after `seconds` unless the owner cancels first."""
        self._countdown = seconds
        self._show_status(GUI_PRINT_COUNTDOWN.format(seconds=seconds))
        self._timer.start()

    def _tick(self) -> None:
        self._countdown -= 1
        if self._countdown <= 0:
            self.allow()
            return
        self._show_status(GUI_PRINT_COUNTDOWN.format(seconds=self._countdown))

    def show_result(self, text: str) -> None:
        """The outcome: 'Sent to <printer> · job <id>' or the error."""
        self._show_status(text)
