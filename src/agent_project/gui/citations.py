"""Cited paths under an answer, and a read-only preview of one of them."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from agent_project.attachments import is_image_path
from agent_project.consts import (
    GUI_PREVIEW_HEIGHT,
    GUI_PREVIEW_MAX_CHARS,
    GUI_PREVIEW_WIDTH,
)


class CitationBar(QWidget):
    """One flat button per cited virtual path, plus the image fields used."""

    opened = Signal(str)

    def __init__(self, cited: list[str], fields: list[str]) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for virtual in cited:
            button = QPushButton(virtual)
            button.setObjectName("cite")
            button.setFlat(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, v=virtual: self.opened.emit(v)
            )
            row.addWidget(button)
        if fields:
            note = QLabel("fields: " + ", ".join(fields))
            note.setObjectName("hint")
            row.addWidget(note)
        row.addStretch(1)


class PreviewDialog(QDialog):
    """Read-only text or image preview. Only the virtual path is shown."""

    def __init__(self, virtual: str, host: Path, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(virtual)
        self.resize(GUI_PREVIEW_WIDTH, GUI_PREVIEW_HEIGHT)
        layout = QVBoxLayout(self)
        layout.addWidget(_preview_widget(host))
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)


def _preview_widget(host: Path) -> QWidget:
    if is_image_path(host):
        pixmap = QPixmap(str(host))
        if not pixmap.isNull():
            label = QLabel()
            label.setPixmap(pixmap)
            area = QScrollArea()
            area.setWidget(label)
            return area
    editor = QPlainTextEdit()
    editor.setReadOnly(True)
    try:
        text = host.read_text(encoding="utf-8")[:GUI_PREVIEW_MAX_CHARS]
    except (OSError, UnicodeDecodeError):
        text = "No preview for this file."
    editor.setPlainText(text)
    return editor
