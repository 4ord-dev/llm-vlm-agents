"""The widget that shows the content of the open file, one per file kind."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from agent_project.files.viewer import (
    BINARY_MESSAGE,
    FILE_BINARY,
    FILE_ERROR,
    FILE_MARKDOWN,
    FILE_TOO_LARGE,
    TOO_LARGE_MESSAGE,
    OpenFile,
)
from agent_project.gui.icons import icon_pixmap
from agent_project.gui.theme import TOKENS
from agent_project.gui.viewer_consts import (
    BODY_NAME,
    PLACEHOLDER_ICON,
    PLACEHOLDER_ICON_PX,
    SIZE_DECIMALS,
    SIZE_STEP,
    SIZE_UNITS,
)

_BARE_STYLE = "background: transparent; border: none;"
_TEXT_FLAGS = (
    Qt.TextInteractionFlag.TextSelectableByMouse
    | Qt.TextInteractionFlag.TextSelectableByKeyboard
    | Qt.TextInteractionFlag.LinksAccessibleByMouse
)
_PLACEHOLDER_MESSAGES = {
    FILE_BINARY: BINARY_MESSAGE,
    FILE_TOO_LARGE: TOO_LARGE_MESSAGE,
}


def format_size(size: int) -> str:
    """Bytes as `12 B`, `3.4 KB`, `1.2 MB`."""
    value = float(size)
    for unit in SIZE_UNITS[:-1]:
        if value < SIZE_STEP:
            return f"{value:.{SIZE_DECIMALS[unit]}f} {unit}"
        value /= SIZE_STEP
    last = SIZE_UNITS[-1]
    return f"{value:.{SIZE_DECIMALS[last]}f} {last}"


def build_body(opened: OpenFile, text: str) -> QWidget:
    """Markdown as rich text, code as plain monospace, the rest as a placeholder."""
    body = _build(opened, text)
    body.setObjectName(BODY_NAME)
    return body


def _build(opened: OpenFile, text: str) -> QWidget:
    if opened.kind == FILE_MARKDOWN:
        return _markdown(text)
    if opened.kind in _PLACEHOLDER_MESSAGES or opened.kind == FILE_ERROR:
        return _placeholder(opened)
    return _plain(text)


def _markdown(text: str) -> QScrollArea:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.MarkdownText)
    label.setText(text)
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    label.setTextInteractionFlags(_TEXT_FLAGS)
    label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    label.setMargin(TOKENS.spacing.sm)
    label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setStyleSheet(_BARE_STYLE)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(label)
    return scroll


def _plain(text: str) -> QPlainTextEdit:
    edit = QPlainTextEdit()
    edit.setReadOnly(True)
    edit.setFrameShape(QFrame.Shape.NoFrame)
    edit.setStyleSheet(_BARE_STYLE)
    edit.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    edit.setTextInteractionFlags(_TEXT_FLAGS)
    edit.setPlainText(text)
    return edit


def _placeholder(opened: OpenFile) -> QWidget:
    """Icon, name and size where the text would be. Never the body."""
    holder = QWidget()
    column = QVBoxLayout(holder)
    column.setAlignment(Qt.AlignmentFlag.AlignCenter)
    column.setSpacing(TOKENS.spacing.sm)
    icon = QLabel()
    icon.setPixmap(icon_pixmap(PLACEHOLDER_ICON, size=PLACEHOLDER_ICON_PX))
    icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lines = [opened.name]
    if opened.kind != FILE_ERROR:
        lines.append(format_size(opened.size))
    lines.append(opened.message or _PLACEHOLDER_MESSAGES.get(opened.kind, ""))
    column.addWidget(icon)
    for line in lines:
        label = QLabel(line)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setWordWrap(True)
        label.setTextInteractionFlags(_TEXT_FLAGS)
        column.addWidget(label)
    return holder
