"""A small card for a file the agent wrote: kind, name, what it holds, Open."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import GUI_FILE_KIND_LABELS, GUI_FILE_OPEN
from agent_project.gui.theme import TOKENS


class FileCard(QFrame):
    """Shows a written file; Open asks the window to open it by virtual path."""

    open_requested = Signal(str)

    def __init__(
        self, virtual: str, kind: str, detail: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.virtual = virtual
        self.setObjectName("file-card")
        row = QHBoxLayout(self)
        margin = TOKENS.spacing.md
        row.setContentsMargins(margin, margin, margin, margin)
        row.setSpacing(margin)
        self.kind_label = QLabel(GUI_FILE_KIND_LABELS.get(kind, kind.upper()))
        self.kind_label.setObjectName("section-title")
        text = QVBoxLayout()
        self.name_label = QLabel(virtual.rsplit("/", 1)[-1])
        self.detail_label = QLabel(detail)
        self.detail_label.setObjectName("hint")
        text.addWidget(self.name_label)
        text.addWidget(self.detail_label)
        self.open_button = QPushButton(GUI_FILE_OPEN)
        self.open_button.clicked.connect(lambda: self.open_requested.emit(self.virtual))
        row.addWidget(self.kind_label)
        row.addLayout(text, 1)
        row.addWidget(self.open_button)
