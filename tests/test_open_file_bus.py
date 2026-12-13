"""The open file follows a tool write, a disk watch, and a delete."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_OVERWRITE,
    STATUS_OK,
    WRITE_MODE_REPLACE,
)
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui.viewer_consts import FILE_DELETED
from agent_project.policy import PolicyState
from agent_project.write_tools import write_text_file

_ROOT = "/data"
_NOTE = "/data/note.txt"
_PAGE = "/data/page.md"
_ORIGINAL = "alpha\n"
_AGENT = "beta\n"
_TYPED = "mine "


def _host(window, name: str) -> Path:
    _virtual, folder = window._chat.store.resolve(_ROOT)
    return Path(folder) / name


def _open(window, virtual: str, editing: bool = False):
    window.show()
    window._viewer.trust.trust_file(virtual)
    window._open_file(virtual)
    if editing:
        window._set_mode(MODE_EDITING)
    QApplication.processEvents()


def _replace(window, virtual: str, text: str) -> None:
    gate = ConfirmationGate()
    gate.grant(ACTION_OVERWRITE, virtual)
    result = write_text_file(
        window._chat.store,
        virtual,
        text,
        WRITE_MODE_REPLACE,
        gate,
        PolicyState(),
    )
    assert result.status == STATUS_OK
    QApplication.processEvents()


def test_write_text_file_updates_reading_and_editing(make_window) -> None:
    window = make_window()
    _host(window, "note.txt").write_text(_ORIGINAL, encoding="utf-8")
    _open(window, _NOTE)
    _replace(window, _NOTE, _AGENT)
    assert window._viewer_page.editor().toPlainText() == _AGENT
    window._set_mode(MODE_EDITING)
    _replace(window, _NOTE, "gamma\n")
    assert window._viewer_page.editor().toPlainText() == "gamma\n"


def test_a_markdown_reading_view_shows_the_new_text(make_window) -> None:
    window = make_window()
    _host(window, "page.md").write_text("# Hello\n", encoding="utf-8")
    _open(window, _PAGE)
    _replace(window, _PAGE, "# Goodbye\n")
    labels = [
        label.text()
        for label in window._viewer_page.findChildren(QLabel)
        if "Goodbye" in label.text()
    ]
    assert labels


def test_a_disk_change_updates_the_viewer_without_a_tool_emit(make_window) -> None:
    window = make_window()
    host = _host(window, "note.txt")
    host.write_text(_ORIGINAL, encoding="utf-8")
    _open(window, _NOTE)
    assert str(host) in window._disk_watch.files()
    assert str(host.parent) in window._disk_watch.directories()
    host.write_text(_AGENT, encoding="utf-8")
    window._disk_watch.poke_directory(str(host.parent))
    window._disk_watch.flush()
    QApplication.processEvents()
    assert window._viewer_page.editor().toPlainText() == _AGENT
    assert str(host) in window._disk_watch.files()


def test_saving_does_not_reload_the_buffer(make_window) -> None:
    window = make_window()
    host = _host(window, "note.txt")
    host.write_text(_ORIGINAL, encoding="utf-8")
    _open(window, _NOTE, editing=True)
    editor = window._viewer_page.editor()
    QTest.keyClicks(editor, _TYPED)
    window._save_open_file()
    window._disk_watch.poke_file(str(host))
    window._disk_watch.flush()
    QApplication.processEvents()
    assert editor.toPlainText() == _TYPED + _ORIGINAL
    assert not window._viewer_page.conflict_bar.isVisible()


def test_deleting_the_open_file_keeps_unsaved_edits(make_window) -> None:
    window = make_window()
    host = _host(window, "note.txt")
    host.write_text(_ORIGINAL, encoding="utf-8")
    _open(window, _NOTE, editing=True)
    editor = window._viewer_page.editor()
    QTest.keyClicks(editor, _TYPED)
    host.unlink()
    window._disk_watch.poke_directory(str(host.parent))
    window._disk_watch.flush()
    QApplication.processEvents()
    shown = [label.text() for label in window._viewer_page.findChildren(QLabel)]
    assert FILE_DELETED in shown
    buffer = window._unsaved.get(_NOTE)
    assert buffer is not None and buffer.modified
    assert buffer.current == _TYPED + _ORIGINAL
