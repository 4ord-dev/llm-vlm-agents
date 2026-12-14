"""Trash in the file tree: menus, Move to Trash with Undo, Delete, Empty Trash, keys."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication

from agent_project.consts import (
    GUI_FILES_DELETE_KEYS,
    GUI_FILES_TRASH_KEYS,
    GUI_TOAST_MS,
    GUI_TOAST_UNDO_MS,
    SECTION_FILES,
)
from agent_project.gui import file_tree_dialogs
from agent_project.gui.file_tree_consts import (
    CHOICE_CANCEL,
    CHOICE_DELETE,
    CHOICE_EMPTY,
    CHOICE_TRASH,
    ITEM_COPY_REAL,
    ITEM_COPY_VIRTUAL,
    ITEM_DELETE,
    ITEM_EMPTY_TRASH,
    ITEM_NEW_FILE,
    ITEM_NEW_FOLDER,
    ITEM_TRASH,
    LABEL_DELETE_PERMANENT,
    LABEL_EMPTY_TRASH,
    LABEL_UNDO,
    REASON_TRASH_EMPTY,
    TEXT_MOVED_TO_TRASH,
)
from agent_project.gui.glass_dialog import GlassDialog
from agent_project.gui.popups import GlassMenu
from agent_project.gui.viewer_consts import LABEL_COPY_REAL, LABEL_COPY_VIRTUAL

DATA = "/data"
TRASH = "/trash"
FILE = "note.txt"
FOLDER = "docs"
INNER = "inside.txt"


@pytest.fixture
def window(make_window):
    window = make_window()
    data = Path(window._chat.store.resolve(DATA)[1])
    trash = Path(window._chat.store.resolve(TRASH)[1])
    (data / FILE).write_text("keep me")
    (data / FOLDER).mkdir(exist_ok=True)
    (data / FOLDER / INNER).write_text("z")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    window._data, window._trash = data, trash
    window._viewer.trust.trust_path(DATA)
    panel = window._dock.page(SECTION_FILES)
    panel.expand(panel.node(DATA))
    return window


def _panel(window):
    return window._dock.page(SECTION_FILES)


def _stored(window) -> list[str]:
    return sorted(p.name for p in window._trash.iterdir() if p.name != ".info")


def _menu(window, virtual: str) -> GlassMenu:
    panel = _panel(window)
    return panel.actions().menu_for(panel.node(virtual))


def _action(menu: GlassMenu, item_id: str):
    return next(a for a in menu.actions() if a.data() == item_id)


def _ids(menu: GlassMenu) -> list[str]:
    return [a.data() for a in menu.actions() if not a.isSeparator()]


def _answer(monkeypatch, *choices: str) -> list[str]:
    texts: list[str] = []
    left = list(choices)

    def fake(_parent, _title, text, _buttons) -> str:
        texts.append(text)
        return left.pop(0)

    monkeypatch.setattr(file_tree_dialogs, "ask", fake)
    return texts


def _trash_note(window, monkeypatch) -> str:
    """Trash the file with no dialog allowed; return where it was stored."""
    _answer(monkeypatch)
    panel = _panel(window)
    panel.actions().trash(panel.node(f"{DATA}/{FILE}"))
    return f"{TRASH}/{_stored(window)[-1]}"


def test_a_trash_item_offers_only_delete_permanently_and_the_paths(window) -> None:
    panel = _panel(window)
    panel.actions().trash(panel.node(f"{DATA}/{FILE}"))
    panel.expand(panel.node(TRASH))
    menu = _menu(window, f"{TRASH}/{FILE}")
    try:
        assert _ids(menu) == [ITEM_DELETE, ITEM_COPY_VIRTUAL, ITEM_COPY_REAL]
        assert _action(menu, ITEM_DELETE).text() == LABEL_DELETE_PERMANENT
        assert [a.text() for a in menu.actions() if not a.isSeparator()][1:] == [
            LABEL_COPY_VIRTUAL,
            LABEL_COPY_REAL,
        ]
    finally:
        menu.deleteLater()


def test_the_trash_root_menu_empties_only_when_something_is_there(
    window, monkeypatch
) -> None:
    empty = _menu(window, TRASH)
    try:
        assert ITEM_DELETE not in _ids(empty)
        assert ITEM_TRASH not in _ids(empty)
        action = _action(empty, ITEM_EMPTY_TRASH)
        assert action.text() == LABEL_EMPTY_TRASH
        assert not action.isEnabled()
        assert action.toolTip() == REASON_TRASH_EMPTY
        for item in (ITEM_NEW_FILE, ITEM_NEW_FOLDER):
            assert not _action(empty, item).isEnabled()
    finally:
        empty.deleteLater()
    _trash_note(window, monkeypatch)
    _panel(window).refresh()
    full = _menu(window, TRASH)
    try:
        assert _action(full, ITEM_EMPTY_TRASH).isEnabled()
    finally:
        full.deleteLater()


def test_move_to_trash_asks_nothing_and_the_toast_undo_restores_it(
    window, monkeypatch
) -> None:
    texts = _answer(monkeypatch)
    panel = _panel(window)
    panel.actions().trash(panel.node(f"{DATA}/{FILE}"))
    assert texts == []
    assert not (window._data / FILE).exists()
    assert _stored(window) == [FILE]
    toast = window._toast
    assert toast.text() == TEXT_MOVED_TO_TRASH.format(name=FILE)
    assert toast.action_button.text() == LABEL_UNDO
    assert toast.action_button.isVisible()
    assert toast._timer.interval() == GUI_TOAST_UNDO_MS
    assert GUI_TOAST_UNDO_MS != GUI_TOAST_MS
    toast.action_button.click()
    assert (window._data / FILE).read_text() == "keep me"
    assert _stored(window) == []
    assert not toast.action_button.isVisible() or toast._action_call is None


def test_undo_returns_a_renamed_trash_copy_to_its_original_name(
    window, monkeypatch
) -> None:
    _trash_note(window, monkeypatch)
    (window._data / FILE).write_text("second")
    _panel(window).refresh()
    _trash_note(window, monkeypatch)
    assert _stored(window) == ["note (2).txt", FILE]
    window._toast.action_button.click()
    assert (window._data / FILE).read_text() == "second"
    assert _stored(window) == [FILE]


def test_a_plain_toast_has_no_button_and_ignores_the_mouse(window) -> None:
    toast = window._toast
    toast.show_action("Moved", LABEL_UNDO, lambda: None)
    toast.show_message("Hello")
    assert not toast.action_button.isVisible()
    assert toast._timer.interval() == GUI_TOAST_MS
    assert toast.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_a_folder_with_unsaved_files_warns_before_trash(window, monkeypatch) -> None:
    panel = _panel(window)
    node = panel.node(f"{DATA}/{FOLDER}")
    texts = _answer(monkeypatch, CHOICE_CANCEL, CHOICE_TRASH)
    unsaved = [f"{DATA}/{FOLDER}/{INNER}"]
    with monkeypatch.context() as scoped:
        scoped.setattr(window._unsaved, "unsaved", lambda: unsaved)
        panel.actions().trash(node)
        assert len(texts) == 1
        assert (window._data / FOLDER).exists()
        panel.actions().trash(node)
    assert len(texts) == 2
    assert not (window._data / FOLDER).exists()
    assert _stored(window) == [FOLDER]


def test_a_folder_without_unsaved_files_is_trashed_without_a_question(
    window, monkeypatch
) -> None:
    texts = _answer(monkeypatch)
    panel = _panel(window)
    panel.actions().trash(panel.node(f"{DATA}/{FOLDER}"))
    assert texts == []
    assert _stored(window) == [FOLDER]


def test_delete_confirms_and_the_bytes_are_gone_for_good(window, monkeypatch) -> None:
    texts = _answer(monkeypatch, CHOICE_CANCEL, CHOICE_DELETE)
    panel = _panel(window)
    node = panel.node(f"{DATA}/{FILE}")
    panel.actions().delete(node)
    assert (window._data / FILE).exists()
    panel.actions().delete(node)
    assert not (window._data / FILE).exists()
    assert _stored(window) == []
    assert texts[0] == "Permanently delete “note.txt”? This can't be undone."


def test_deleting_inside_trash_removes_it_permanently(window, monkeypatch) -> None:
    stored = _trash_note(window, monkeypatch)
    panel = _panel(window)
    panel.refresh()
    panel.expand(panel.node(TRASH))
    _answer(monkeypatch, CHOICE_DELETE)
    panel.actions().delete(panel.node(stored))
    assert _stored(window) == []


def test_empty_trash_confirms_and_empties(window, monkeypatch) -> None:
    _trash_note(window, monkeypatch)
    panel = _panel(window)
    texts = _answer(monkeypatch, CHOICE_CANCEL, CHOICE_EMPTY)
    panel.actions().empty_trash()
    assert _stored(window) == [FILE]
    panel.actions().empty_trash()
    assert _stored(window) == []
    assert texts == ["Permanently delete 1 item in Trash?"] * 2


def test_the_destructive_buttons_use_the_danger_style(qapp) -> None:
    buttons = (("Delete", CHOICE_DELETE), ("Cancel", CHOICE_CANCEL))
    dialog = file_tree_dialogs.ChoiceDialog(None, "T", "x", buttons)
    try:
        assert isinstance(dialog, GlassDialog)
        assert dialog.buttons[CHOICE_DELETE].property("danger") is True
        assert not dialog.buttons[CHOICE_CANCEL].property("danger")
        assert dialog.buttons[CHOICE_DELETE].isDefault()
        assert dialog.choice == CHOICE_CANCEL
    finally:
        dialog.close()
        dialog.deleteLater()


def test_the_shortcuts_trash_and_delete_the_selected_item(window, monkeypatch) -> None:
    panel = _panel(window)
    keys = [shortcut.key() for shortcut in panel._remove_keys]
    assert keys == [
        QKeySequence(GUI_FILES_TRASH_KEYS),
        *(QKeySequence(item) for item in GUI_FILES_DELETE_KEYS),
    ]
    trash_key, *delete_keys = panel._remove_keys
    texts = _answer(monkeypatch, CHOICE_DELETE)
    trash_key.activated.emit()
    assert texts == []
    assert (window._data / FILE).exists()
    panel.select(panel.node(f"{DATA}/{FILE}"))
    delete_keys[0].activated.emit()
    assert len(texts) == 1
    assert not (window._data / FILE).exists()
    assert _stored(window) == []
    panel.select(panel.node(f"{DATA}/{FOLDER}"))
    trash_key.activated.emit()
    assert _stored(window) == [FOLDER]
    panel.refresh()
    panel.expand(panel.node(TRASH))
    panel.select(panel.node(f"{TRASH}/{FOLDER}"))
    trash_key.activated.emit()
    assert _stored(window) == [FOLDER]
