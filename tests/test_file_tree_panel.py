"""The folder button opens the file tree: lazy folders, selection, keyboard."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from agent_project.consts import GUI_FILES_EMPTY, SECTION_CHATS, SECTION_FILES
from agent_project.files.tree import FileTree

DATA_ROOT = "/data"
FOLDER = "docs"
FILE = "readme.txt"
NESTED = "inner.txt"
EMPTY_FOLDER = "void"


@pytest.fixture
def window(make_window):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    host = Path(host)
    (host / FOLDER).mkdir(parents=True, exist_ok=True)
    (host / FOLDER / NESTED).write_text("x")
    (host / EMPTY_FOLDER).mkdir(exist_ok=True)
    (host / FILE).write_text("y")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


def _panel(window):
    return window._dock.page(SECTION_FILES)


def _node(window, virtual: str):
    panel = _panel(window)
    node = panel.node(virtual)
    assert node is not None, virtual
    return node


def _open_data(window):
    panel = _panel(window)
    panel.expand(_node(window, DATA_ROOT))
    return panel


def test_folder_button_opens_the_tree_page_not_a_menu_or_dialog(window) -> None:
    window._rail.select_section(SECTION_CHATS)
    button = window._rail.section_button(SECTION_FILES)
    assert button.menu() is None
    button.click()
    QApplication.processEvents()
    assert window._rail.current_section() == SECTION_FILES
    assert window._dock._stack.currentWidget() is _panel(window)
    dialogs = [
        w
        for w in QApplication.topLevelWidgets()
        if isinstance(w, QDialog) and w.isVisible()
    ]
    assert dialogs == []
    button.click()
    assert window._rail.current_section() == ""


def test_expanding_lists_once_and_shows_children(window, monkeypatch) -> None:
    calls: list[str] = []
    original = FileTree.list_children

    def spy(self, virtual):
        calls.append(virtual)
        return original(self, virtual)

    monkeypatch.setattr(FileTree, "list_children", spy)
    panel = _panel(window)
    root = _node(window, DATA_ROOT)
    panel.expand(root)
    assert calls == [DATA_ROOT]
    names = [child.row.name for child in root.child_nodes]
    assert {EMPTY_FOLDER, FOLDER, FILE} <= set(names)
    assert names.index(FOLDER) < names.index(FILE)
    panel.collapse(root)
    panel.expand(root)
    assert calls == [DATA_ROOT]
    assert root.expanded


def test_empty_folder_shows_a_muted_empty_row(window) -> None:
    panel = _open_data(window)
    empty = _node(window, f"{DATA_ROOT}/{EMPTY_FOLDER}")
    panel.expand(empty)
    labels = [label.text() for label in empty.body.findChildren(QLabel)]
    assert labels == [GUI_FILES_EMPTY]


def test_selection_stays_until_another_row_is_chosen(window) -> None:
    panel = _open_data(window)
    first = _node(window, f"{DATA_ROOT}/{FOLDER}")
    second = _node(window, f"{DATA_ROOT}/{FILE}")
    first.row.clicked.emit()
    assert panel.selected_node() is first
    assert first.row.selected
    QApplication.processEvents()
    assert first.row.selected
    second.row.clicked.emit()
    assert panel.selected_node() is second
    assert second.row.selected
    assert not first.row.selected


def test_tooltip_is_the_virtual_path(window) -> None:
    _open_data(window)
    row = _node(window, f"{DATA_ROOT}/{FILE}").row
    assert row.toolTip() == f"{DATA_ROOT}/{FILE}"


def test_right_expands_and_left_collapses(window) -> None:
    panel = _panel(window)
    root = _node(window, DATA_ROOT)
    panel.select(root)
    panel.setFocus()
    QTest.keyClick(panel, Qt.Key.Key_Right)
    assert root.expanded
    QTest.keyClick(panel, Qt.Key.Key_Right)
    assert panel.selected_node() is root.child_nodes[0]
    QTest.keyClick(panel, Qt.Key.Key_Left)
    assert panel.selected_node() is root
    QTest.keyClick(panel, Qt.Key.Key_Left)
    assert not root.expanded


def test_down_and_type_ahead_move_the_selection(window) -> None:
    panel = _open_data(window)
    root = _node(window, DATA_ROOT)
    panel.select(root)
    panel.setFocus()
    QTest.keyClick(panel, Qt.Key.Key_Down)
    assert panel.selected_node() is root.child_nodes[0]
    QTest.keyClick(panel, Qt.Key.Key_R)
    assert panel.selected_node().row.name == FILE
    QTest.keyClick(panel, Qt.Key.Key_Return)
    assert not panel.selected_node().row.is_dir


def test_expanded_paths_are_virtual_and_restore_drops_missing_ones(window) -> None:
    panel = _open_data(window)
    panel.select(_node(window, f"{DATA_ROOT}/{FILE}"))
    assert panel.expanded_paths() == [DATA_ROOT]
    panel.restore([DATA_ROOT, f"{DATA_ROOT}/gone"], f"{DATA_ROOT}/gone")
    assert panel.node(f"{DATA_ROOT}/gone") is None
