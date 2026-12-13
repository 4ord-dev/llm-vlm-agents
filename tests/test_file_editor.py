"""Editing mode: a real text box, a dot while modified, and Cmd+S to save."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import MODE_EDITING, MODE_READING
from agent_project.gui.code_editor import CodeEditor
from agent_project.gui.popups import GlassMenu
from agent_project.gui.viewer_consts import (
    LABEL_SAVE,
    LABEL_TRUST_FILE,
    MODIFIED_DOT,
    TAB_SPACES,
)

DATA_ROOT = "/data"
NOTE = "note.txt"
NOTE_VIRTUAL = f"{DATA_ROOT}/{NOTE}"
MARKDOWN = "doc.md"
ORIGINAL = "one\ntwo\n"
TYPED = "new "


@pytest.fixture
def window(make_window):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / NOTE).write_text(ORIGINAL, encoding="utf-8")
    (Path(host) / MARKDOWN).write_text("# Title\n\ttabbed\n", encoding="utf-8")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


@pytest.fixture
def menus(monkeypatch):
    shown: list[GlassMenu] = []
    monkeypatch.setattr(GlassMenu, "exec", lambda self, *_args: shown.append(self))
    return shown


def _host(window, name: str) -> Path:
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    return Path(host) / name


def _edit(window, name: str = NOTE, trusted: bool = True) -> CodeEditor:
    virtual = f"{DATA_ROOT}/{name}"
    if trusted:
        window._viewer.trust.trust_file(virtual)
    window._open_file(virtual)
    window._set_mode(MODE_EDITING if trusted else MODE_READING)
    QApplication.processEvents()
    editor = window._viewer_page.editor()
    assert isinstance(editor, CodeEditor)
    return editor


def _press_save(window) -> None:
    QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Save))
    QApplication.processEvents()


def test_typing_marks_the_file_modified_and_shows_the_dot(window) -> None:
    editor = _edit(window)
    assert not editor.isReadOnly()
    assert window._viewer.open_file.modified is False
    QTest.keyClicks(editor, TYPED)
    assert editor.toPlainText().startswith(TYPED)
    assert window._viewer.open_file.modified is True
    assert window._topbar.model_pill.text() == f"{NOTE} {MODIFIED_DOT}"


def test_undo_restores_the_text_and_clears_the_dot(window) -> None:
    editor = _edit(window)
    QTest.keyClicks(editor, TYPED)
    editor.undo()
    assert editor.toPlainText() == ORIGINAL
    assert window._viewer.open_file.modified is False
    assert window._topbar.model_pill.text() == NOTE


def test_save_shortcut_writes_once_and_clears_modified(window) -> None:
    editor = _edit(window)
    QTest.keyClicks(editor, TYPED)
    _press_save(window)
    assert _host(window, NOTE).read_text(encoding="utf-8") == TYPED + ORIGINAL
    assert _host(window, f"{NOTE}.bak").read_text(encoding="utf-8") == ORIGINAL
    assert window._viewer.open_file.modified is False
    assert window._topbar.model_pill.text() == NOTE
    assert editor.toPlainText() == TYPED + ORIGINAL
    _press_save(window)
    assert _host(window, NOTE).read_text(encoding="utf-8") == TYPED + ORIGINAL


def test_save_menu_item_shows_only_while_modified_and_saves(window, menus) -> None:
    editor = _edit(window)
    window._topbar.model_pill.click()
    assert LABEL_SAVE not in [a.text() for a in menus[-1].actions()]
    QTest.keyClicks(editor, TYPED)
    window._topbar.model_pill.click()
    save = [a for a in menus[-1].actions() if a.text() == LABEL_SAVE]
    assert len(save) == 1
    save[0].trigger()
    assert _host(window, NOTE).read_text(encoding="utf-8") == TYPED + ORIGINAL


def test_untrusted_save_asks_for_trust_and_writes_only_after_it(window, menus) -> None:
    editor = _edit(window, trusted=False)
    editor.appendPlainText(TYPED)
    assert window._viewer.open_file.modified is True
    _press_save(window)
    assert len(menus) == 1
    assert _host(window, NOTE).read_text(encoding="utf-8") == ORIGINAL
    trust = [a for a in menus[-1].actions() if a.text() == LABEL_TRUST_FILE]
    trust[0].trigger()
    assert _host(window, NOTE).read_text(encoding="utf-8") == f"{ORIGINAL}\n{TYPED}"
    assert window._viewer.open_file.modified is False


def test_conflict_keeps_the_buffer_and_the_modified_flag(window) -> None:
    editor = _edit(window)
    QTest.keyClicks(editor, TYPED)
    _host(window, NOTE).write_text("outside\n", encoding="utf-8")
    _press_save(window)
    assert _host(window, NOTE).read_text(encoding="utf-8") == "outside\n"
    assert editor.toPlainText() == TYPED + ORIGINAL
    assert window._viewer.open_file.modified is True


def test_mode_switch_keeps_unsaved_text_and_scroll(window) -> None:
    lines = "".join(f"line {number}\n" for number in range(400))
    _host(window, NOTE).write_text(lines, encoding="utf-8")
    editor = _edit(window)
    editor.appendPlainText(TYPED)
    bar = editor.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    shown = bar.value()
    window._set_mode(MODE_READING)
    window._set_mode(MODE_EDITING)
    QApplication.processEvents()
    assert window._viewer_page.editor() is editor
    assert editor.toPlainText().endswith(TYPED)
    assert editor.verticalScrollBar().value() == shown
    assert window._viewer.open_file.modified is True


def test_markdown_edits_as_source_and_reading_shows_the_edit(window) -> None:
    editor = _edit(window, MARKDOWN)
    assert window._viewer_page.body() is editor
    assert editor.toPlainText().startswith("# Title")
    QTest.keyClicks(editor, TYPED)
    window._set_mode(MODE_READING)
    label = window._viewer_page.body().widget()
    assert TYPED in label.text()
    assert window._viewer.open_file.modified is True


def test_tab_inserts_spaces_unless_the_file_uses_tabs(window) -> None:
    editor = _edit(window)
    QTest.keyClick(editor, Qt.Key.Key_Tab)
    assert editor.toPlainText().startswith(" " * TAB_SPACES)
    tabbed = _edit(window, MARKDOWN)
    QTest.keyClick(tabbed, Qt.Key.Key_Tab)
    assert tabbed.toPlainText().startswith("\t")
