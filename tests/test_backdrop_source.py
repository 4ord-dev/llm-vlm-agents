"""The glass blurs the view on show, and rebuilds when that view changes."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import (
    BACKDROP_CONTENT_DEBOUNCE_MS,
    BACKDROP_SCROLL_SETTLE_MS,
    GUI_SHELL_RELAYOUT_MS,
    SECTION_FILES,
)
from agent_project.gui import backdrop

DATA_ROOT = "/data"
LONG = f"{DATA_ROOT}/long.txt"
LINES = 400
KEYSTROKES = 20
_SETTLE = 6
_WAIT_MS = GUI_SHELL_RELAYOUT_MS * 3


def _settle() -> None:
    for _ in range(_SETTLE):
        QApplication.processEvents()


def _wait(extra_ms: int = 0) -> None:
    QTest.qWait(_WAIT_MS + extra_ms)
    _settle()


def _window(make_window):
    window = make_window()
    host = Path(window._chat.store.resolve(DATA_ROOT)[1])
    (host / "long.txt").write_text(
        "".join(f"line number {n}\n" for n in range(LINES)), encoding="utf-8"
    )
    window._log.add_user("hello")
    window.resize(1000, 800)
    window.show()
    _wait()
    return window


def _open_long(window):
    window._viewer.trust.trust_file(LONG)
    window._open_file(LONG)
    _wait()
    return window._viewer_page.editor()


def test_the_blur_source_follows_chat_file_and_usage(make_window) -> None:
    window = _window(make_window)
    assert window._backdrop.source() is window._log
    _open_long(window)
    assert window._backdrop.source() is window._viewer_page
    window._close_viewer()
    assert window._backdrop.source() is window._log
    window._show_usage()
    assert window._backdrop.source() is window._usage
    window._leave_usage()
    assert window._backdrop.source() is window._log


def test_an_empty_chat_blurs_the_empty_state(make_window) -> None:
    window = make_window()
    window.show()
    _wait()
    assert window._backdrop.source() is window._empty


def test_scrolling_the_viewer_refreshes_the_backdrop(make_window) -> None:
    window = _window(make_window)
    editor = _open_long(window)
    before = backdrop.builds()
    bar = editor.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    _wait(BACKDROP_SCROLL_SETTLE_MS)
    assert backdrop.builds() > before


def test_typing_in_the_viewer_rebuilds_once_not_per_key(make_window) -> None:
    window = _window(make_window)
    editor = _open_long(window)
    before = backdrop.builds()
    for _ in range(KEYSTROKES):
        editor.insertPlainText("x")
    _wait(BACKDROP_CONTENT_DEBOUNCE_MS)
    built = backdrop.builds() - before
    assert 1 <= built < KEYSTROKES


def test_the_side_panel_opening_refreshes_the_backdrop(make_window) -> None:
    window = _window(make_window)
    _open_long(window)
    window._rail.select_section("")
    _wait()
    before = backdrop.builds()
    window._rail.select_section(SECTION_FILES)
    _wait()
    assert backdrop.builds() > before


def test_the_unsaved_dock_opening_refreshes_the_backdrop(make_window) -> None:
    window = _window(make_window)
    editor = _open_long(window)
    editor.insertPlainText("edit")
    window._close_viewer()
    _wait()
    before = backdrop.builds()
    window._refresh_unsaved_dock()
    _wait()
    assert backdrop.builds() > before
