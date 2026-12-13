"""The right dock lists unsaved files other than the one on screen."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui.theme import TOKENS

DATA_ROOT = "/data"
FIRST = "a.txt"
SECOND = "b.txt"
FIRST_VIRTUAL = f"{DATA_ROOT}/{FIRST}"
SECOND_VIRTUAL = f"{DATA_ROOT}/{SECOND}"
ORIGINAL = "one\ntwo\n"
TYPED = "new "


@pytest.fixture
def window(make_window):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    for name in (FIRST, SECOND):
        (Path(host) / name).write_text(ORIGINAL, encoding="utf-8")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


def _edit(window, virtual: str = FIRST_VIRTUAL) -> None:
    window._viewer.trust.trust_file(virtual)
    window._open_file(virtual)
    window._set_mode(MODE_EDITING)
    QApplication.processEvents()
    QTest.keyClicks(window._viewer_page.editor(), TYPED)
    QApplication.processEvents()


def _dock_paths(window) -> list[str]:
    return [item.virtual for item in window._unsaved_dock.items()]


def test_unsaved_file_on_screen_keeps_the_dock_hidden(window) -> None:
    _edit(window)
    assert window._unsaved.unsaved() == [FIRST_VIRTUAL]
    assert not window._unsaved_dock.isVisible()


def test_going_back_to_chat_shows_the_file_in_the_dock(window) -> None:
    _edit(window)
    window._close_viewer()
    QApplication.processEvents()
    assert window._unsaved_dock.isVisible()
    assert _dock_paths(window) == [FIRST_VIRTUAL]
    assert window._unsaved_dock.items()[0].toolTip() == FIRST_VIRTUAL
    dock, column = window._unsaved_dock.geometry(), window._column.geometry()
    gap = TOKENS.spacing.md
    assert dock.top() == gap
    assert window.height() - dock.bottom() - 1 == gap
    assert column.right() < dock.left()


def test_other_unsaved_file_stays_listed_while_one_is_open(window) -> None:
    _edit(window)
    _edit(window, SECOND_VIRTUAL)
    assert _dock_paths(window) == [FIRST_VIRTUAL]


def test_saving_the_file_hides_the_dock(window) -> None:
    _edit(window)
    window._close_viewer()
    window._unsaved_dock.items()[0].clicked.emit(FIRST_VIRTUAL)
    QApplication.processEvents()
    QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Save))
    QApplication.processEvents()
    assert window._unsaved.unsaved() == []
    window._close_viewer()
    QApplication.processEvents()
    assert not window._unsaved_dock.isVisible()


def test_clicking_an_item_reopens_the_file_with_its_edits(window) -> None:
    _edit(window)
    window._close_viewer()
    QApplication.processEvents()
    item = window._unsaved_dock.items()[0]
    QTest.mouseClick(item, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert window._viewer.open_file.virtual == FIRST_VIRTUAL
    editor = window._viewer_page.editor()
    assert editor.toPlainText() == TYPED + ORIGINAL
    assert window._viewer.open_file.mode == MODE_EDITING
    assert window._viewer.open_file.modified is True
    assert not window._unsaved_dock.isVisible()
