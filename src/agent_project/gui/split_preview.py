"""The right half of the split viewer: the file as Reading or Visual shows it."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QScrollArea, QScrollBar, QVBoxLayout, QWidget

from agent_project.files.viewer import FILE_SVG, MODE_READING, OpenFile
from agent_project.gui.split_consts import SPLIT_ERROR_NAME, SPLIT_PREVIEW_NAME
from agent_project.gui.svg_view import SvgProblem, SvgView
from agent_project.gui.theme import TOKENS, qt_color
from agent_project.gui.viewer_body import build_body
from agent_project.gui.zoom_consts import SVG_ERROR_LINE


class SplitPreview(QWidget):
    """Markdown goes through the Reading renderer. SVG goes through the Visual one.

    An SVG that cannot be drawn keeps the last picture and shows one error line.
    """

    def __init__(self, opened: OpenFile, text: str) -> None:
        super().__init__()
        self.setObjectName(SPLIT_PREVIEW_NAME)
        self._svg = opened.kind == FILE_SVG
        self._view: QWidget
        if self._svg:
            self._view = SvgView(text)
        else:
            self._view = build_body(replace(opened, mode=MODE_READING), text)
        self._error = QLabel()
        self._error.setObjectName(SPLIT_ERROR_NAME)
        self._error.setWordWrap(True)
        self._error.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._error.setStyleSheet(f"color: {qt_color(TOKENS.danger).name()};")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(TOKENS.spacing.xs)
        column.addWidget(self._view, 1)
        column.addWidget(self._error)
        self._show_problem(self._view.problem if self._svg else None)

    def update_text(self, text: str) -> None:
        """Show `text`. A source that cannot be drawn leaves the picture as it was."""
        if isinstance(self._view, SvgView):
            self._show_problem(self._view.load(text))
            return
        label = self._view.widget() if isinstance(self._view, QScrollArea) else None
        if isinstance(label, QLabel):
            label.setText(text)

    def error_text(self) -> str:
        """The error line on show, or an empty string."""
        return self._error.text()

    def view(self) -> QWidget:
        return self._view

    def scroll_bar(self) -> QScrollBar | None:
        """The vertical bar of a Markdown preview. A picture has none."""
        if isinstance(self._view, QScrollArea):
            return self._view.verticalScrollBar()
        return None

    def _show_problem(self, problem: SvgProblem | None) -> None:
        if problem is None:
            self._error.clear()
            self._error.hide()
            return
        self._error.setText(
            SVG_ERROR_LINE.format(line=problem.line, message=problem.message)
        )
        self._error.show()
