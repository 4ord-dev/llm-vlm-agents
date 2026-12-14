"""The file tree context menu: items, disabled states, inline edits, delete, trust."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.devices.backends.mock import VIRTUAL_NAME, MockBackend
from agent_project.devices.constants import CMD_MKDIR, CMD_WRITE_FILE, MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.ops import (
    INVALID_NAME,
    OFFLINE_MESSAGE,
    READ_ONLY_MESSAGE,
    UNSUPPORTED_MESSAGE,
)
from agent_project.files.tree import FileTree
from agent_project.gui import file_tree_actions, file_tree_dialogs
from agent_project.gui.file_tree_consts import (
    CHOICE_CANCEL,
    CHOICE_DELETE,
    CHOICE_FILE,
    CHOICE_PATH,
    CHOICE_TRASH,
    DEFAULT_FILE_NAME,
    DEFAULT_FOLDER_NAME,
    ITEM_COPY_REAL,
    ITEM_DELETE,
    ITEM_NEW_FILE,
    ITEM_NEW_FOLDER,
    ITEM_RENAME,
    ITEM_REVEAL,
    ITEM_TRASH,
    LABEL_DELETE,
    LABEL_MOVE_TO_TRASH,
    LABEL_NEW_FILE,
    LABEL_NEW_FOLDER,
    LABEL_OPEN,
    LABEL_RENAME,
    LABEL_REVEAL_FINDER,
    NOUN_ITEMS,
    REASON_REMOTE_REVEAL,
    REASON_ROOT_FIXED,
    TEXT_DELETE,
    TEXT_DELETE_FOLDER,
)
from agent_project.gui.file_tree_menu import build_menu, menu_states
from agent_project.gui.popups import GlassMenu
from agent_project.gui.viewer_consts import LABEL_COPY_REAL, LABEL_COPY_VIRTUAL

DATA_ROOT = "/data"
FOLDER = "docs"
FILE = "readme.txt"
PHONE = "dev-1"
HOME = "/device/dev-1/home"


@pytest.fixture
def hub(tmp_path: Path):
    backend = MockBackend()
    made = DeviceHub(backend, tmp_path / "devices.json")
    made.backend = backend
    yield made
    made.close()


@pytest.fixture
def window(make_window):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / FOLDER).mkdir(parents=True, exist_ok=True)
    (Path(host) / FILE).write_text("y")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    window._host = Path(host)
    return window


def _panel(window):
    panel = window._dock.page(SECTION_FILES)
    panel.expand(panel.node(DATA_ROOT))
    return panel


def _trust_data(window) -> None:
    window._viewer.trust.trust_path(DATA_ROOT)


def _labels(menu: GlassMenu) -> list[str]:
    return [action.text() for action in menu.actions() if not action.isSeparator()]


def _action(menu: GlassMenu, item_id: str):
    return next(a for a in menu.actions() if a.data() == item_id)


def _type_and_enter(row, text: str) -> None:
    assert row.editor is not None
    row.editor.setText(text)
    QTest.keyClick(row.editor, Qt.Key.Key_Return)
    QApplication.processEvents()


def _answer(monkeypatch, *choices: str) -> list[str]:
    asked: list[str] = []
    left = list(choices)

    def fake(_parent, title, _text, _buttons) -> str:
        asked.append(title)
        return left.pop(0)

    monkeypatch.setattr(file_tree_dialogs, "ask", fake)
    return asked


def test_menu_items_follow_the_node_type(window) -> None:
    panel = _panel(window)
    actions = panel.actions()
    common = [LABEL_NEW_FILE, LABEL_NEW_FOLDER, LABEL_RENAME]
    common += [LABEL_MOVE_TO_TRASH, LABEL_DELETE]
    common += [LABEL_COPY_VIRTUAL, LABEL_COPY_REAL, LABEL_REVEAL_FINDER]
    file_menu = actions.menu_for(panel.node(f"{DATA_ROOT}/{FILE}"))
    folder_menu = actions.menu_for(panel.node(f"{DATA_ROOT}/{FOLDER}"))
    try:
        assert _labels(file_menu) == [*common, LABEL_OPEN]
        assert _labels(folder_menu) == common
        separators = [a.isSeparator() for a in file_menu.actions()]
        assert separators.count(True) == 4
        assert file_menu.defaultAction().data() == ITEM_TRASH
    finally:
        file_menu.deleteLater()
        folder_menu.deleteLater()


def test_a_root_cannot_be_renamed_or_deleted(window) -> None:
    panel = _panel(window)
    menu = panel.actions().menu_for(panel.node(DATA_ROOT))
    try:
        for item in (ITEM_RENAME, ITEM_TRASH, ITEM_DELETE):
            action = _action(menu, item)
            assert not action.isEnabled()
            assert action.toolTip() == REASON_ROOT_FIXED
        assert _action(menu, ITEM_NEW_FILE).isEnabled()
    finally:
        menu.deleteLater()


def _device(hub: DeviceHub, *, virtual: bool = False) -> str:
    hub.backend.include_virtual = virtual
    hub.discover(1)
    found = next(
        item for item in hub.list_devices() if (item.name == VIRTUAL_NAME) == virtual
    )
    hub.pair(found.id, MOCK_CODE)
    hub.connect(found.id)
    return found.id


def _states(store, hub, virtual: str, *, is_dir: bool = True):
    tree = FileTree(store, hub)
    states = menu_states(tree, hub, virtual, virtual, is_dir=is_dir, is_root=False)
    return {state.id: state for state in states if state is not None}


def test_read_only_offline_and_missing_tools_are_disabled_with_a_reason(
    store, hub: DeviceHub
) -> None:
    device_id = _device(hub, virtual=True)
    docs = f"/device/{device_id}/docs"
    read_only = _states(store, hub, docs)
    assert not read_only[ITEM_NEW_FILE].enabled
    assert read_only[ITEM_NEW_FILE].reason == READ_ONLY_MESSAGE
    assert read_only[ITEM_REVEAL].reason == REASON_REMOTE_REVEAL
    hub.disconnect(device_id)
    offline = _states(store, hub, docs)
    assert offline[ITEM_NEW_FOLDER].reason == OFFLINE_MESSAGE


def test_a_device_without_write_tools_says_it_cannot(
    store, hub: DeviceHub, qapp
) -> None:
    device_id = _device(hub)
    device = hub.device(device_id)
    device.capabilities = [
        item for item in device.capabilities if item not in (CMD_WRITE_FILE, CMD_MKDIR)
    ]
    home = f"/device/{device_id}/home"
    states = _states(store, hub, home)
    assert states[ITEM_NEW_FILE].reason == UNSUPPORTED_MESSAGE
    assert states[ITEM_NEW_FOLDER].reason == UNSUPPORTED_MESSAGE
    assert states[ITEM_RENAME].enabled
    assert not states[ITEM_DELETE].enabled
    menu = build_menu(
        None,
        [states[ITEM_NEW_FILE], None, states[ITEM_RENAME]],
        {},  # type: ignore[arg-type]
    )
    try:
        assert not menu.actions()[0].isEnabled()
        assert menu.actions()[0].toolTip() == UNSUPPORTED_MESSAGE
        assert menu.actions()[2].isEnabled()
    finally:
        menu.deleteLater()


def test_right_click_selects_the_row_and_opens_its_menu(window, monkeypatch) -> None:
    panel = _panel(window)
    shown: list[list[str]] = []
    monkeypatch.setattr(
        GlassMenu, "exec", lambda self, _pos=None: shown.append(_labels(self))
    )
    node = panel.node(f"{DATA_ROOT}/{FILE}")
    node.row.context_requested.emit(QPoint(0, 0))
    assert panel.selected_node() is node
    assert shown and LABEL_OPEN in shown[0]


def test_inline_rename_commits_with_enter_and_selects_the_new_row(window) -> None:
    panel = _panel(window)
    _trust_data(window)
    node = panel.node(f"{DATA_ROOT}/{FILE}")
    panel.actions().rename(node)
    assert node.row.editor.selectedText() == FILE
    _type_and_enter(node.row, "renamed.txt")
    assert (window._host / "renamed.txt").read_text() == "y"
    assert not (window._host / FILE).exists()
    assert panel.selected_path() == f"{DATA_ROOT}/renamed.txt"


def test_inline_rename_cancels_with_escape(window) -> None:
    panel = _panel(window)
    _trust_data(window)
    node = panel.node(f"{DATA_ROOT}/{FILE}")
    panel.actions().rename(node)
    node.row.editor.setText("other.txt")
    QTest.keyClick(node.row.editor, Qt.Key.Key_Escape)
    QApplication.processEvents()
    assert node.row.editor is None
    assert (window._host / FILE).exists()
    assert not (window._host / "other.txt").exists()


def test_an_invalid_name_shows_a_message_and_keeps_the_edit_open(window) -> None:
    panel = _panel(window)
    _trust_data(window)
    node = panel.node(f"{DATA_ROOT}/{FILE}")
    panel.actions().rename(node)
    _type_and_enter(node.row, "a/b")
    assert node.row.editor is not None
    assert node.row.error_text() == INVALID_NAME
    assert (window._host / FILE).exists()
    _type_and_enter(node.row, "fixed.txt")
    assert (window._host / "fixed.txt").exists()


def test_new_file_and_folder_exist_only_after_enter(window) -> None:
    panel = _panel(window)
    _trust_data(window)
    root = panel.node(DATA_ROOT)
    panel.actions().new_item(root, directory=False)
    row = root.body_layout.itemAt(0).widget()
    assert row.editor.text() == DEFAULT_FILE_NAME
    assert row.editor.selectedText() == DEFAULT_FILE_NAME
    assert not (window._host / DEFAULT_FILE_NAME).exists()
    _type_and_enter(row, "fresh.txt")
    assert (window._host / "fresh.txt").is_file()
    assert panel.selected_path() == f"{DATA_ROOT}/fresh.txt"
    panel.actions().new_item(panel.node(f"{DATA_ROOT}/{FILE}"), directory=True)
    folder_row = root.body_layout.itemAt(0).widget()
    assert folder_row.editor.text() == DEFAULT_FOLDER_NAME
    QTest.keyClick(folder_row.editor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert (window._host / DEFAULT_FOLDER_NAME).is_dir()


def test_escape_on_a_new_row_creates_nothing(window) -> None:
    panel = _panel(window)
    _trust_data(window)
    root = panel.node(DATA_ROOT)
    panel.actions().new_item(root, directory=False)
    row = root.body_layout.itemAt(0).widget()
    QTest.keyClick(row.editor, Qt.Key.Key_Escape)
    QApplication.processEvents()
    assert not (window._host / DEFAULT_FILE_NAME).exists()
    assert root.body_layout.indexOf(row) == -1


@pytest.mark.parametrize(
    ("choice", "expected"),
    [("keep", "taken copy.txt"), ("replace", "taken.txt"), ("cancel", "")],
)
def test_a_taken_name_offers_replace_keep_or_cancel(
    window, monkeypatch, choice: str, expected: str
) -> None:
    panel = _panel(window)
    _trust_data(window)
    (window._host / "taken.txt").write_text("old")
    asked = _answer(monkeypatch, choice)
    root = panel.node(DATA_ROOT)
    panel.actions().new_item(root, directory=False)
    _type_and_enter(root.body_layout.itemAt(0).widget(), "taken.txt")
    assert len(asked) == 1
    assert (window._host / "taken.txt").read_text() == (
        "" if choice == "replace" else "old"
    )
    if expected:
        assert (window._host / expected).exists()
    else:
        assert sorted(p.name for p in window._host.glob("taken*")) == ["taken.txt"]


def test_delete_asks_first_and_removes_the_bytes(window, monkeypatch) -> None:
    panel = _panel(window)
    _trust_data(window)
    node = panel.node(f"{DATA_ROOT}/{FILE}")
    texts: list[str] = []

    def fake(_parent, _title, text, _buttons) -> str:
        texts.append(text)
        return CHOICE_CANCEL if len(texts) == 1 else CHOICE_DELETE

    monkeypatch.setattr(file_tree_dialogs, "ask", fake)
    panel.actions().delete(node)
    assert (window._host / FILE).exists()
    panel.actions().delete(node)
    assert not (window._host / FILE).exists()
    _virtual, trash_host = window._chat.store.resolve("/trash")
    assert not [p for p in Path(trash_host).iterdir() if p.name != ".info"]
    assert texts[0] == TEXT_DELETE.format(name=FILE)
    assert panel.node(f"{DATA_ROOT}/{FILE}") is None
    assert panel.node(DATA_ROOT).expanded


def test_deleting_a_folder_mentions_its_contents(window, monkeypatch) -> None:
    panel = _panel(window)
    (window._host / FOLDER / "inner.txt").write_text("z")
    texts: list[str] = []

    def fake(_parent, _title, text, _buttons) -> str:
        texts.append(text)
        return CHOICE_CANCEL

    monkeypatch.setattr(file_tree_dialogs, "ask", fake)
    panel.actions().delete(panel.node(f"{DATA_ROOT}/{FOLDER}"))
    expected = TEXT_DELETE_FOLDER.format(name=FOLDER, count=1, items="item")
    assert texts == [expected]
    assert NOUN_ITEMS not in expected
    assert (window._host / FOLDER).exists()


@pytest.mark.parametrize("choice", [CHOICE_FILE, CHOICE_PATH, CHOICE_CANCEL])
def test_an_untrusted_change_asks_for_trust_then_retries_once(
    window, monkeypatch, choice: str
) -> None:
    panel = _panel(window)
    path = f"{DATA_ROOT}/{FILE}"
    trust = window._viewer.trust
    asked = _answer(monkeypatch, choice)
    node = panel.node(path)
    panel.actions().rename(node)
    _type_and_enter(node.row, "trusted.txt")
    assert len(asked) == 1
    if choice == CHOICE_CANCEL:
        assert (window._host / FILE).exists()
        assert not trust.is_trusted(path)
        return
    assert (window._host / "trusted.txt").exists()
    renamed = f"{DATA_ROOT}/trusted.txt"
    assert trust.is_trusted(renamed)
    assert trust.is_trusted(path) is (choice == CHOICE_PATH)
    assert trust.is_trusted(f"{DATA_ROOT}/other") is (choice == CHOICE_PATH)


def test_still_untrusted_after_the_retry_shows_the_message(window, monkeypatch) -> None:
    panel = _panel(window)
    monkeypatch.setattr(window._viewer.trust, "trust_file", lambda _path: None)
    asked = _answer(monkeypatch, CHOICE_FILE)
    node = panel.node(f"{DATA_ROOT}/{FILE}")
    panel.actions().rename(node)
    _type_and_enter(node.row, "never.txt")
    assert len(asked) == 1
    assert node.row.error_text()
    assert (window._host / FILE).exists()


def test_copy_paths_and_reveal(window, monkeypatch) -> None:
    panel = _panel(window)
    node = panel.node(f"{DATA_ROOT}/{FILE}")
    menu = panel.actions().menu_for(node)
    revealed: list[Path] = []
    monkeypatch.setattr(file_tree_actions, "reveal_host", revealed.append)
    clipboard = QApplication.clipboard()
    try:
        _action(menu, "copy_virtual").trigger()
        assert clipboard.text() == f"{DATA_ROOT}/{FILE}"
        _action(menu, ITEM_COPY_REAL).trigger()
        assert Path(clipboard.text()) == window._host / FILE
        _action(menu, ITEM_REVEAL).trigger()
        assert revealed == [window._host / FILE]
    finally:
        clipboard.clear()
        menu.deleteLater()


def test_open_in_the_menu_activates_the_file(window) -> None:
    panel = _panel(window)
    opened: list[str] = []
    panel.file_activated.connect(opened.append)
    menu = panel.actions().menu_for(panel.node(f"{DATA_ROOT}/{FILE}"))
    try:
        _action(menu, "open").trigger()
    finally:
        menu.deleteLater()
    assert opened == [f"{DATA_ROOT}/{FILE}"]


def test_the_choice_dialog_returns_the_button_pressed(qapp) -> None:
    buttons = (("Move to Trash", CHOICE_TRASH), ("Cancel", CHOICE_CANCEL))
    dialog = file_tree_dialogs.ChoiceDialog(None, "Title", "Text", buttons)
    try:
        assert dialog.choice == CHOICE_CANCEL
        dialog.buttons[CHOICE_TRASH].click()
        assert dialog.choice == CHOICE_TRASH
    finally:
        dialog.close()
        dialog.deleteLater()
