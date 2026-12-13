"""Closing the window with unsaved files asks first: Save all, Discard, Cancel."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import GUI_QUIT_NOT_SAVED
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui.quit_dialog import QuitDialog

DATA_ROOT = "/data"
NAME = "note.txt"
VIRTUAL = f"{DATA_ROOT}/{NAME}"
ORIGINAL = "one\ntwo\n"
TYPED = "new "


@pytest.fixture
def edited(make_window):
    """A window whose note has unsaved edits. Buffers are cleared at the end."""
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    path = Path(host) / NAME
    path.write_text(ORIGINAL, encoding="utf-8")
    window.show()
    window._viewer.trust.trust_file(VIRTUAL)
    window._open_file(VIRTUAL)
    window._set_mode(MODE_EDITING)
    QApplication.processEvents()
    QTest.keyClicks(window._viewer_page.editor(), TYPED)
    QApplication.processEvents()
    yield window, path
    for virtual in window._unsaved.unsaved():
        window._unsaved.revert(virtual)


def _answer(window, pick: Callable[[QuitDialog], object], seen: list) -> None:
    def slot() -> None:
        dialog = window.findChild(QuitDialog)
        seen.append(dialog)
        seen.append(dialog.isVisible())
        seen.append(dialog.body.text())
        pick(dialog).click()

    QTimer.singleShot(0, window, slot)


def test_quitting_with_unsaved_edits_shows_the_dialog(edited) -> None:
    window, path = edited
    seen: list = []
    _answer(window, lambda dialog: dialog.cancel_button, seen)
    window.close()
    assert isinstance(seen[0], QuitDialog)
    assert seen[1] is True
    assert NAME in seen[2]
    assert str(path.parent) not in seen[2]


def test_cancel_keeps_the_window_and_the_edits(edited) -> None:
    window, path = edited
    _answer(window, lambda dialog: dialog.cancel_button, [])
    window.close()
    assert window.isVisible()
    assert window._unsaved.get(VIRTUAL).modified is True
    assert path.read_text(encoding="utf-8") == ORIGINAL


def test_discard_closes_without_saving(edited) -> None:
    window, path = edited
    _answer(window, lambda dialog: dialog.discard_button, [])
    window.close()
    assert not window.isVisible()
    assert path.read_text(encoding="utf-8") == ORIGINAL


def test_save_all_writes_the_edits_and_closes(edited) -> None:
    window, path = edited
    _answer(window, lambda dialog: dialog.save_button, [])
    window.close()
    assert not window.isVisible()
    assert path.read_text(encoding="utf-8") == TYPED + ORIGINAL
    assert window._unsaved.unsaved() == []


def test_a_refused_save_keeps_the_window_open_and_says_why(edited, monkeypatch) -> None:
    window, path = edited
    shown: list[str] = []
    monkeypatch.setattr(window._toast, "show_message", shown.append)
    path.write_text("changed elsewhere\n", encoding="utf-8")
    _answer(window, lambda dialog: dialog.save_button, [])
    window.close()
    assert window.isVisible()
    assert len(shown) == 1
    assert shown[0].startswith(GUI_QUIT_NOT_SAVED.format(name=NAME, reason="")[:-1])
    assert path.read_text(encoding="utf-8") == "changed elsewhere\n"
    assert window._unsaved.get(VIRTUAL).modified is True


def test_quitting_without_unsaved_files_asks_nothing(make_window) -> None:
    window = make_window()
    window.show()
    QApplication.processEvents()
    window.close()
    assert not window.isVisible()
