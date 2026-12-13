"""Split: source left, live preview right, a divider, scroll sync, agent changes."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import MODE_SPLIT
from agent_project.gui.split_consts import (
    SPLIT_DEBOUNCE_MS,
    SPLIT_DEFAULT_RATIO,
    SPLIT_MIN_PANE_PX,
)
from agent_project.gui.svg_view import SvgView

DATA_ROOT = "/data"
NOTE = "note.md"
ICON = "icon.svg"
WIDTH = 200
SVG_SOURCE = (
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="50">\n'
    '<rect width="10" height="10"/>\n</svg>\n'
)
LONG_NOTE = "".join(f"line {number}\n\n" for number in range(300))
TYPED = "typed "
AGENT_TEXT = "agent wrote this\n"
DEBOUNCE_WAIT_MS = SPLIT_DEBOUNCE_MS + 150
DRAG_PX = 120
RATIO_TOLERANCE = 0.02
HALF = 0.5


def _host(window, name: str) -> Path:
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    return Path(host) / name


@pytest.fixture
def window(make_window, still_motion):
    window = make_window()
    (_host(window, NOTE)).write_text(LONG_NOTE, encoding="utf-8")
    (_host(window, ICON)).write_text(SVG_SOURCE, encoding="utf-8")
    window.resize(1100, 700)
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    yield window


def _split(window, name: str):
    virtual = f"{DATA_ROOT}/{name}"
    window._viewer.trust.trust_file(virtual)
    window._open_file(virtual)
    window._set_mode(MODE_SPLIT)
    QApplication.processEvents()
    view = window._viewer_page.split_view()
    assert view is not None
    return view


def _preview_text(view) -> str:
    return view.preview.view().widget().text()


def _drag(view, dx: int) -> None:
    handle = view.handle(1)
    start = QPointF(handle.rect().center())
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=start.toPoint())
    moved = QMouseEvent(
        QEvent.Type.MouseMove,
        start + QPointF(dx, 0),
        handle.mapToGlobal(start + QPointF(dx, 0)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(handle, moved)
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=start.toPoint())


def test_split_opens_half_and_half_with_a_minimum_pane(window) -> None:
    view = _split(window, NOTE)
    assert view.ratio() == pytest.approx(SPLIT_DEFAULT_RATIO, abs=RATIO_TOLERANCE)
    assert window._viewer_page.editor().minimumWidth() == SPLIT_MIN_PANE_PX
    assert view.preview.minimumWidth() == SPLIT_MIN_PANE_PX
    assert window._viewer_page.editor().isVisible()
    assert view.preview.isVisible()


def test_typing_updates_the_preview_after_the_debounce(window) -> None:
    view = _split(window, NOTE)
    before = _preview_text(view)
    QTest.keyClicks(window._viewer_page.editor(), TYPED)
    assert view.pending()
    assert _preview_text(view) == before
    QTest.qWait(DEBOUNCE_WAIT_MS)
    assert not view.pending()
    assert _preview_text(view).startswith(TYPED)


def test_dragging_the_divider_resizes_and_the_ratio_survives(
    window, make_window
) -> None:
    view = _split(window, NOTE)
    _drag(view, DRAG_PX)
    assert view.ratio() > SPLIT_DEFAULT_RATIO + RATIO_TOLERANCE
    saved = view.ratio()
    again = make_window()
    again.resize(1100, 700)
    again.show()
    QApplication.processEvents()
    reopened = _split(again, NOTE)
    assert reopened.ratio() == pytest.approx(saved, abs=RATIO_TOLERANCE)


def test_scroll_sync_moves_the_other_pane_both_ways(window) -> None:
    view = _split(window, NOTE)
    editor_bar = window._viewer_page.editor().verticalScrollBar()
    preview_bar = view.preview.scroll_bar()
    assert preview_bar.maximum() > 0
    editor_bar.setValue(editor_bar.maximum() // 2)
    assert preview_bar.value() / preview_bar.maximum() == pytest.approx(HALF, abs=0.05)
    preview_bar.setValue(0)
    assert editor_bar.value() == 0
    window._actions_panel.sync_button.setChecked(False)
    editor_bar.setValue(editor_bar.maximum())
    assert preview_bar.value() == 0


def test_an_invalid_svg_keeps_the_last_good_preview(window) -> None:
    view = _split(window, ICON)
    picture = view.preview.view()
    assert isinstance(picture, SvgView)
    assert picture.content_size().width() == WIDTH
    editor = window._viewer_page.editor()
    editor.moveCursor(editor.textCursor().MoveOperation.End)
    QTest.keyClicks(editor, "<")
    QTest.qWait(DEBOUNCE_WAIT_MS)
    assert view.preview.error_text().startswith("Line ")
    assert picture.has_picture()
    assert picture.content_size().width() == WIDTH
    QTest.keyClick(editor, Qt.Key.Key_Backspace)
    QTest.qWait(DEBOUNCE_WAIT_MS)
    assert view.preview.error_text() == ""


def test_an_agent_change_updates_both_panes(window) -> None:
    view = _split(window, NOTE)
    _host(window, NOTE).write_text(AGENT_TEXT, encoding="utf-8")
    window._on_file_changed(f"{DATA_ROOT}/{NOTE}")
    QApplication.processEvents()
    assert window._viewer_page.editor().toPlainText() == AGENT_TEXT
    assert _preview_text(view).startswith(AGENT_TEXT.strip())
    assert window._viewer.open_file.modified is False
