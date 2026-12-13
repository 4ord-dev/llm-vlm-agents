"""The file panel follows the disk: deletes, the refresh button, hidden files."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QDialog

from agent_project.consts import (
    GUI_FILES_GONE,
    GUI_FILES_HIDDEN_TIP,
    GUI_FILES_REFRESH_TIP,
    SECTION_FILES,
    STATUS_OK,
)
from agent_project.gui import motion
from agent_project.write_tools import delete_file

DATA_ROOT = "/data"
KEPT = "kept.txt"
DOOMED = "doomed.txt"
FOLDER = "docs"
NESTED = "inner.txt"
BACKUP = "note.md.bak"
DENIED = ".ssh"


@pytest.fixture
def window(make_window):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    host = Path(host)
    (host / KEPT).write_text("k")
    (host / DOOMED).write_text("d")
    (host / FOLDER).mkdir(exist_ok=True)
    (host / FOLDER / NESTED).write_text("n")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    panel = window._dock.page(SECTION_FILES)
    panel.expand(panel.node(DATA_ROOT))
    panel.expand(panel.node(f"{DATA_ROOT}/{FOLDER}"))
    return window


def _host(window) -> Path:
    return Path(window._chat.store.resolve(DATA_ROOT)[1])


def _panel(window):
    return window._dock.page(SECTION_FILES)


def _has(window, name: str, folder: str = DATA_ROOT) -> bool:
    return _panel(window).node(f"{folder}/{name}") is not None


def test_an_agent_delete_removes_the_node(window, yes_gate) -> None:
    store = window._chat.store
    assert _has(window, DOOMED)
    result = delete_file(store, f"{DATA_ROOT}/{DOOMED}", yes_gate)
    assert result.status == STATUS_OK
    QApplication.processEvents()
    assert not _has(window, DOOMED)
    assert _has(window, KEPT)


def test_a_file_removed_behind_the_app_goes_on_refresh(window) -> None:
    (_host(window) / DOOMED).unlink()
    assert _has(window, DOOMED)
    button = _panel(window).header.refresh_button
    assert button.toolTip() == GUI_FILES_REFRESH_TIP
    button.click()
    assert not _has(window, DOOMED)


def test_refresh_keeps_open_folders_and_the_selection(window) -> None:
    panel = _panel(window)
    inner = f"{DATA_ROOT}/{FOLDER}/{NESTED}"
    panel.select(panel.node(inner))
    (_host(window) / DOOMED).unlink()
    (_host(window) / FOLDER / "late.txt").write_text("l")
    panel.refresh()
    assert panel.node(f"{DATA_ROOT}/{FOLDER}").expanded
    assert panel.selected_path() == inner
    assert _has(window, "late.txt", f"{DATA_ROOT}/{FOLDER}")
    assert not _has(window, DOOMED)


def test_refresh_spins_with_motion_and_snaps_when_still(window) -> None:
    button = _panel(window).header.refresh_button
    button.click()
    assert button.spin_animation is None
    motion.set_enabled(True)
    try:
        button.click()
        assert button.spin_animation is not None
    finally:
        motion.set_enabled(False)


def test_opening_a_missing_file_removes_it_and_toasts(window) -> None:
    virtual = f"{DATA_ROOT}/{DOOMED}"
    (_host(window) / DOOMED).unlink()
    window._open_file(virtual)
    QApplication.processEvents()
    assert not _has(window, DOOMED)
    assert window._toast.text() == GUI_FILES_GONE
    assert not window._viewer_shown
    dialogs = [
        w
        for w in QApplication.topLevelWidgets()
        if isinstance(w, QDialog) and w.isVisible()
    ]
    assert dialogs == []


def test_a_missing_file_that_was_open_returns_to_the_chat(window) -> None:
    virtual = f"{DATA_ROOT}/{DOOMED}"
    window._open_file(virtual)
    assert window._viewer_shown
    (_host(window) / DOOMED).unlink()
    window._open_file(virtual)
    assert not window._viewer_shown
    assert window._stack.currentWidget() is not window._viewer_page
    assert window._toast.text() == GUI_FILES_GONE


def test_hidden_toggle_reveals_a_backup_and_hides_it_again(window) -> None:
    panel = _panel(window)
    (_host(window) / BACKUP).write_text("old")
    (_host(window) / DENIED).mkdir()
    panel.refresh()
    assert not _has(window, BACKUP)
    assert panel.header.hidden_button.toolTip() == GUI_FILES_HIDDEN_TIP
    panel.header.hidden_button.click()
    assert panel.show_hidden()
    assert _has(window, BACKUP)
    assert not _has(window, DENIED)
    panel.header.hidden_button.click()
    assert not panel.show_hidden()
    assert not _has(window, BACKUP)


def test_hidden_choice_is_saved_with_the_ui_state(window) -> None:
    from agent_project.gui.ui_persistence import UI_FILES_HIDDEN

    panel = _panel(window)
    assert window._ui_snapshot()[UI_FILES_HIDDEN] is False
    panel.set_show_hidden(True)
    assert window._ui_snapshot()[UI_FILES_HIDDEN] is True
    assert panel.header.hidden_button.isChecked()
