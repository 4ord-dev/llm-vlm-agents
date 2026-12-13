"""A file opened from the tree stands in for the chat, with trust and mode chrome."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import MODE_EDITING, MODE_READING
from agent_project.gui.popups import GlassMenu
from agent_project.gui.viewer_consts import (
    LABEL_COPY_REAL,
    LABEL_COPY_VIRTUAL,
    LABEL_SAVE,
    LABEL_TRUST_CANCEL,
    LABEL_TRUST_FILE,
    LABEL_TRUST_PATH,
    VIEWER_MODE_EDITING,
    VIEWER_MODE_READING,
)

DATA_ROOT = "/data"
FOLDER = "docs"
NOTE = "note.md"
NESTED = "deep.txt"
NOTE_VIRTUAL = f"{DATA_ROOT}/{NOTE}"
NESTED_VIRTUAL = f"{DATA_ROOT}/{FOLDER}/{NESTED}"


@pytest.fixture
def window(make_window):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    host = Path(host)
    (host / FOLDER).mkdir(parents=True, exist_ok=True)
    (host / NOTE).write_text("# Title\n\nbody\n")
    (host / FOLDER / NESTED).write_text("deep")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


@pytest.fixture
def menus(monkeypatch):
    """Menus are recorded instead of run, so a test can pick an action."""
    shown: list[GlassMenu] = []
    monkeypatch.setattr(GlassMenu, "exec", lambda self, *_args: shown.append(self))
    return shown


def _click(window, virtual: str) -> None:
    panel = window._files_panel
    panel.reveal(virtual)
    panel.node(virtual).row.clicked.emit()
    QApplication.processEvents()


def _pick(menu: GlassMenu, prefix: str) -> None:
    actions = [a for a in menu.actions() if a.text().startswith(prefix)]
    assert len(actions) == 1, [a.text() for a in menu.actions()]
    actions[0].trigger()


def test_clicking_a_file_shows_the_viewer_and_hides_the_chat(window) -> None:
    _click(window, NOTE_VIRTUAL)
    assert window._stack.currentWidget() is window._viewer_page
    assert not window._log.isVisible()
    assert not window._composer.isVisible()
    assert window._viewer.open_file.virtual == NOTE_VIRTUAL
    window._show_empty(True)
    assert window._stack.currentWidget() is window._viewer_page


def test_back_and_usage_leave_the_viewer(window) -> None:
    _click(window, NOTE_VIRTUAL)
    window._viewer_page.back_button.click()
    assert window._viewer.open_file is None
    assert window._stack.currentWidget() is not window._viewer_page
    assert window._composer.isVisible()
    _click(window, NOTE_VIRTUAL)
    window._show_usage()
    assert window._viewer.open_file is None
    assert window._stack.currentWidget() is window._usage
    _click(window, NOTE_VIRTUAL)
    assert window._stack.currentWidget() is window._viewer_page
    assert window._usage_shown is False


def test_opening_a_chat_closes_the_viewer(window, monkeypatch) -> None:
    from agent_project.gui import app

    _click(window, NOTE_VIRTUAL)
    monkeypatch.setattr(app, "load_chat", lambda *_args: {"turns": [], "messages": []})
    window._open_chat("any")
    assert window._viewer.open_file is None
    assert window._stack.currentWidget() is not window._viewer_page
    assert window._composer.isVisible()
    assert window._topbar.model_pill.text() != NOTE


def test_model_pill_shows_the_file_name_and_then_the_model(window, menus) -> None:
    model_text = window._topbar.model_pill.text()
    _click(window, NOTE_VIRTUAL)
    pill = window._topbar.model_pill
    assert pill.text() == NOTE
    window._update_status()
    assert pill.text() == NOTE
    pill.click()
    assert len(menus) == 1
    assert [a.text() for a in menus[0].actions()][:2] == [
        LABEL_COPY_VIRTUAL,
        LABEL_COPY_REAL,
    ]
    window._viewer_page.back_button.click()
    assert pill.text() == model_text


def test_lock_hides_after_trusting_the_file_and_survives_a_new_window(
    window, menus, make_window
) -> None:
    _click(window, NOTE_VIRTUAL)
    lock = window._topbar.lock_button
    assert lock.isVisible()
    lock.click()
    _pick(menus[-1], LABEL_TRUST_FILE)
    assert not lock.isVisible()
    assert window._viewer.trust.is_trusted(NOTE_VIRTUAL)
    again = make_window()
    again.show()
    again._files_panel.file_activated.emit(NOTE_VIRTUAL)
    QApplication.processEvents()
    assert again._viewer.open_file.virtual == NOTE_VIRTUAL
    assert not again._topbar.lock_button.isVisible()


def test_trust_menu_names_the_parent_path_and_trusts_nested_files(
    window, menus, make_window
) -> None:
    _click(window, NOTE_VIRTUAL)
    window._topbar.lock_button.click()
    labels = [a.text() for a in menus[-1].actions()]
    assert labels == [
        LABEL_TRUST_FILE,
        f"{LABEL_TRUST_PATH}  {DATA_ROOT}",
        LABEL_TRUST_CANCEL,
    ]
    _pick(menus[-1], LABEL_TRUST_PATH)
    assert not window._topbar.lock_button.isVisible()
    again = make_window()
    again._files_panel.file_activated.emit(NESTED_VIRTUAL)
    assert again._viewer.trust.is_trusted(NESTED_VIRTUAL)
    assert not again._topbar.lock_button.isVisible()


def test_cancel_trusts_nothing(window, menus) -> None:
    _click(window, NOTE_VIRTUAL)
    window._topbar.lock_button.click()
    _pick(menus[-1], LABEL_TRUST_CANCEL)
    assert window._topbar.lock_button.isVisible()
    assert not window._viewer.trust.is_trusted(NOTE_VIRTUAL)


def test_file_menu_copies_virtual_and_real_paths(window, menus) -> None:
    _click(window, NOTE_VIRTUAL)
    opened = window._viewer.open_file
    window._topbar.model_pill.click()
    menu = menus[-1]
    labels = [a.text() for a in menu.actions()]
    assert LABEL_SAVE not in labels
    assert not any(opened.real in label for label in labels)
    clipboard = QApplication.clipboard()
    try:
        _pick(menu, LABEL_COPY_VIRTUAL)
        assert clipboard.text() == NOTE_VIRTUAL
        _pick(menu, LABEL_COPY_REAL)
        assert clipboard.text() == opened.real
    finally:
        clipboard.clear()


def test_reveal_in_tree_opens_parents_and_selects(window, menus) -> None:
    _click(window, NESTED_VIRTUAL)
    panel = window._files_panel
    panel.collapse(panel.node(f"{DATA_ROOT}/{FOLDER}"))
    panel.collapse(panel.node(DATA_ROOT))
    window._rail.select_section("")
    window._topbar.model_pill.click()
    _pick(menus[-1], "Reveal")
    assert window._rail.current_section() == SECTION_FILES
    assert panel.node(f"{DATA_ROOT}/{FOLDER}").expanded
    assert panel.selected_path() == NESTED_VIRTUAL


def test_mode_button_sits_left_of_share(window) -> None:
    layout = window._topbar.share_pill.parentWidget().layout()
    assert layout.indexOf(window._topbar.mode_pill) + 1 == layout.indexOf(
        window._topbar.share_pill
    )
    assert not window._topbar.mode_pill.isVisible()
    _click(window, NOTE_VIRTUAL)
    assert window._topbar.mode_pill.isVisible()
    assert window._topbar.mode_pill.text() == VIEWER_MODE_READING


def test_editing_an_untrusted_file_asks_for_trust_first(window, menus) -> None:
    _click(window, NOTE_VIRTUAL)
    mode = window._topbar.mode_pill
    mode.click()
    _pick(menus[-1], VIEWER_MODE_EDITING)
    assert window._viewer.open_file.mode == MODE_READING
    assert mode.text() == VIEWER_MODE_READING
    _pick(menus[-1], LABEL_TRUST_CANCEL)
    assert window._viewer.open_file.mode == MODE_READING
    mode.click()
    _pick(menus[-1], VIEWER_MODE_EDITING)
    _pick(menus[-1], LABEL_TRUST_FILE)
    assert window._viewer.open_file.mode == MODE_EDITING
    assert mode.text() == VIEWER_MODE_EDITING
    assert window._viewer.open_file.modified is False
    mode.click()
    _pick(menus[-1], VIEWER_MODE_READING)
    assert window._viewer.open_file.mode == MODE_READING
