"""Reading mode: markdown as rich text, code as monospace, binary as a placeholder."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QLabel, QPlainTextEdit

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import (
    BINARY_MESSAGE,
    FILE_ERROR,
    MODE_READING,
    TOO_LARGE_MESSAGE,
    VIEWER_MAX_BYTES,
    OpenFile,
)
from agent_project.gui.viewer_body import build_body, format_size

DATA_ROOT = "/data"
PNG_BYTES = b"\x89PNG\r\n\x1a\nsecret-pixels"
LONG_LINE = "x" * 400


@pytest.fixture
def window(make_window):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    host = Path(host)
    (host / "a.md").write_text("# Heading\n\n- one\n- two\n\n[l](http://x.test)\n")
    (host / "code.py").write_text(f"def f():\n    return 1\n\n{LONG_LINE}\n")
    (host / "pic.png").write_bytes(PNG_BYTES)
    (host / "big.txt").write_bytes(b"a" * (VIEWER_MAX_BYTES + 1))
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


def _open(window, name: str):
    window._open_file(f"{DATA_ROOT}/{name}")
    QApplication.processEvents()
    return window._viewer_page.body()


def _labels(widget) -> list[str]:
    return [label.text() for label in widget.findChildren(QLabel)]


def test_markdown_is_rich_text_and_selectable(window) -> None:
    body = _open(window, "a.md")
    label = body.widget()
    assert label.textFormat() == Qt.TextFormat.MarkdownText
    assert label.openExternalLinks()
    assert label.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
    assert label.text().startswith("# Heading")


def test_code_is_monospace_unwrapped_and_keeps_whitespace(window) -> None:
    body = _open(window, "code.py")
    assert isinstance(body, QPlainTextEdit)
    assert body.lineWrapMode() == QPlainTextEdit.LineWrapMode.NoWrap
    fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    assert body.font().family() == fixed.family()
    assert "    return 1" in body.toPlainText()
    assert body.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse


def test_binary_file_shows_the_placeholder_not_the_bytes(window) -> None:
    body = _open(window, "pic.png")
    texts = _labels(body)
    assert BINARY_MESSAGE in texts
    assert "pic.png" in texts
    assert format_size(len(PNG_BYTES)) in texts
    assert not body.findChildren(QPlainTextEdit)
    assert not any("secret-pixels" in text for text in texts)


def test_too_large_file_shows_size_and_message_only(window) -> None:
    body = _open(window, "big.txt")
    texts = _labels(body)
    assert TOO_LARGE_MESSAGE in texts
    assert format_size(VIEWER_MAX_BYTES + 1) in texts
    assert not body.findChildren(QPlainTextEdit)


def test_error_file_shows_its_message(window) -> None:
    host = Path(window._chat.store.resolve(DATA_ROOT)[1])
    (host / "folder.txt").mkdir()
    window._open_file(f"{DATA_ROOT}/folder.txt")
    QApplication.processEvents()
    opened = window._viewer.open_file
    assert opened.kind == FILE_ERROR
    assert opened.message in _labels(window._viewer_page.body())


def test_offline_style_error_does_not_crash(qapp) -> None:
    opened = OpenFile(
        "/device/d/x", "d:/x", "x", FILE_ERROR, MODE_READING, message="Offline"
    )
    assert "Offline" in _labels(build_body(opened, ""))


def test_format_size_steps() -> None:
    assert format_size(12) == "12 B"
    assert format_size(2048) == "2.0 KB"
    assert format_size(3 * 1024 * 1024) == "3.0 MB"
