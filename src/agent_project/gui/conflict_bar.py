"""An inline choice shown above the text when the file changed under unsaved edits."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from agent_project.files.diff import KIND_LINE_ADD, LineChange
from agent_project.gui.theme import TOKENS, qt_color
from agent_project.gui.viewer_consts import (
    CONFLICT_BAR_NAME,
    CONFLICT_TITLE,
    DIFF_ADDED_MARK,
    DIFF_REMOVED_MARK,
    DIFF_VIEW_MAX_LINES,
    LABEL_KEEP_MINE,
    LABEL_LOAD_AGENT,
    LABEL_SHOW_DIFF,
)


class ConflictBar(QFrame):
    """Keep my edits, Load agent's version, or Show diff. Nothing is lost by looking."""

    keep_requested = Signal()
    load_requested = Signal()
    diff_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName(CONFLICT_BAR_NAME)
        self.title = QLabel(CONFLICT_TITLE)
        self.title.setWordWrap(True)
        self.keep_button = QPushButton(LABEL_KEEP_MINE)
        self.load_button = QPushButton(LABEL_LOAD_AGENT)
        self.diff_button = QPushButton(LABEL_SHOW_DIFF)
        self.keep_button.clicked.connect(self.keep_requested)
        self.load_button.clicked.connect(self.load_requested)
        self.diff_button.clicked.connect(self.diff_requested)
        self.diff_view = QPlainTextEdit()
        self.diff_view.setReadOnly(True)
        self.diff_view.setMaximumHeight(
            self.diff_view.fontMetrics().lineSpacing() * DIFF_VIEW_MAX_LINES
        )
        self.diff_view.hide()
        row = QHBoxLayout()
        row.setSpacing(TOKENS.spacing.sm)
        row.addWidget(self.title, 1)
        for button in (self.keep_button, self.load_button, self.diff_button):
            row.addWidget(button)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(TOKENS.spacing.sm)
        column.addLayout(row)
        column.addWidget(self.diff_view)
        self.hide()

    def show_diff(self, changes: list[LineChange]) -> None:
        """List the removed and added lines. The editor's buffer is not touched."""
        self.diff_view.clear()
        cursor = QTextCursor(self.diff_view.document())
        for change in changes:
            added = change.kind == KIND_LINE_ADD
            mark = DIFF_ADDED_MARK if added else DIFF_REMOVED_MARK
            color = TOKENS.success if added else TOKENS.danger
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(qt_color(color)))
            cursor.insertText(f"{mark}{change.text}\n", fmt)
        self.diff_view.show()

    def close_bar(self) -> None:
        self.diff_view.clear()
        self.diff_view.hide()
        self.hide()
