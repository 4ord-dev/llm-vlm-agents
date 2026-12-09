"""The "Print request" card: preview, options, Cancel and Allow this time."""

from __future__ import annotations

import json
import re
import threading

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
    GUI_PRINT_CANCEL_JOB,
    GUI_PRINT_CANCELLED,
    GUI_PRINT_COPIES,
    GUI_PRINT_COPIES_PLURAL,
    GUI_PRINT_COPY,
    GUI_PRINT_COUNTDOWN,
    GUI_PRINT_FAILED,
    GUI_PRINT_NO_PREVIEW,
    GUI_PRINT_PAGES,
    GUI_PRINT_PAPER,
    GUI_PRINT_PRINTER,
    GUI_PRINT_REASON_MAX,
    GUI_PRINT_SENT,
    GUI_PRINT_THUMB_PX,
    GUI_PRINT_TICK_MS,
    GUI_PRINT_TITLE,
    GUI_PRINT_TONE_ERROR,
    GUI_PRINT_TONE_OK,
    GUI_PRINT_ZOOM_PX,
    STATUS_OK,
)
from agent_project.gui.theme import TOKENS
from agent_project.printing.constants import COPIES_MAX, COPIES_MIN, PAPERS
from agent_project.printing.printers import Printer
from agent_project.printing.spool import PrintJob
from agent_project.printing.tools import cancel_job


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0][:GUI_PRINT_REASON_MAX]


class _Clickable(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self.clicked.emit()
        super().mousePressEvent(event)


class PrintCard(QFrame):
    """Shows what will be printed. Nothing is sent until the owner allows it."""

    decided = Signal(bool)
    job_cancel_finished = Signal(str)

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
        if self.printer_box.findData(job.printer) < 0:
            self.printer_box.addItem(job.printer_name or job.printer, job.printer)
        self.printer_box.setCurrentIndex(self.printer_box.findData(job.printer))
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
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.problem_label = QLabel()
        self.problem_label.setObjectName("print-problem")
        self.problem_label.setWordWrap(True)
        self.problem_label.hide()
        layout.addWidget(self.problem_label)
        self.says_label = QLabel()
        self.says_label.setObjectName("hint")
        self.says_label.setWordWrap(True)
        self.says_label.hide()
        layout.addWidget(self.says_label)
        self.cancel_job_button = QPushButton(GUI_PRINT_CANCEL_JOB)
        self.cancel_job_button.hide()
        self.cancel_job_button.clicked.connect(self._cancel_job)
        self.job_cancel_finished.connect(self._job_cancel_done)
        layout.addWidget(self.cancel_job_button, 0, Qt.AlignmentFlag.AlignRight)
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
        for widget in (self.printer_box, self.copies_box, self.paper_box):
            self._read_only(widget)
        for button in (self.cancel_button, self.allow_button):
            button.setEnabled(False)
            button.hide()

    @staticmethod
    def _read_only(widget: QWidget) -> None:
        """Keep the chosen value readable: a disabled box paints almost empty."""
        widget.setProperty("locked", True)
        widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        if isinstance(widget, QSpinBox):
            widget.setReadOnly(True)
            widget.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _show_status(self, text: str, tone: str = "") -> None:
        self.status.setText(text)
        self.set_tone(tone)
        self.status.show()

    def set_tone(self, tone: str) -> None:
        """Colour the status line: `ok` green, `error` red, '' plain."""
        self.status.setProperty("tone", tone)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def expire(self, text: str, tone: str = "") -> None:
        """A run ended before the owner answered. Leave a settled card alone."""
        if not self.allow_button.isEnabled() or self.cancel_job_button.isVisible():
            return
        self._lock()
        self.cancel_job_button.setEnabled(False)
        self._show_status(text, tone)

    def allow(self) -> None:
        """Take the options as shown, then let the agent's call go through."""
        if not self.allow_button.isEnabled():
            return
        self.job.printer = str(self.printer_box.currentData() or self.job.printer)
        self.job.printer_name = self.printer_box.currentText()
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

    def show_result(self, reply: dict[str, object]) -> None:
        """The outcome of `print_document` as one short coloured line, and Cancel job.

        The tool's own message is longer: the model needs it, the card does not.
        """
        job_id = str(reply.get("job_id") or "")
        problem = str(reply.get("problem") or "")
        printer_message = str(reply.get("printer_message") or "")
        failed = bool(problem) or reply.get("status", STATUS_OK) != STATUS_OK
        if failed:
            reason = problem or _first_sentence(str(reply.get("message") or ""))
            self._show_status(
                GUI_PRINT_FAILED.format(reason=reason), GUI_PRINT_TONE_ERROR
            )
        else:
            self._show_status(self._sent_text(reply), GUI_PRINT_TONE_OK)
        self.problem_label.hide()
        show_message = failed and bool(printer_message)
        self.says_label.setVisible(show_message)
        self.says_label.setText(printer_message if show_message else "")
        self.cancel_job_button.setVisible(bool(reply.get("queued")) and bool(job_id))

    def _sent_text(self, reply: dict[str, object]) -> str:
        copies = int(reply.get("copies") or self.job.copies)
        return GUI_PRINT_SENT.format(
            printer=str(reply.get("printer_name") or self.job.printer_name),
            copies=copies,
            unit=GUI_PRINT_COPY if copies == 1 else GUI_PRINT_COPIES_PLURAL,
            paper=str(reply.get("paper") or self.job.paper),
        )

    def _cancel_job(self) -> None:
        """The owner's click is the consent; `cancel` runs off the GUI thread."""
        self.cancel_job_button.setEnabled(False)

        def work() -> None:
            reply = json.loads(cancel_job(self.job).text)
            self.job_cancel_finished.emit(str(reply.get("message", "")))

        threading.Thread(target=work, daemon=True).start()

    def _job_cancel_done(self, text: str) -> None:
        self.cancel_job_button.hide()
        self.problem_label.hide()
        self.says_label.hide()
        self._show_status(text)
