"""Dragging files: reorder in the dock, and drop into the chat as attachments."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QDropEvent, QMouseEvent, QPointingDevice
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui import file_tree_rows, unsaved_dock
from agent_project.gui.file_drag import file_mime

DATA_ROOT = "/data"
FIRST = "a.txt"
SECOND = "b.txt"
FIRST_VIRTUAL = f"{DATA_ROOT}/{FIRST}"
SECOND_VIRTUAL = f"{DATA_ROOT}/{SECOND}"
ORIGINAL = "one\ntwo\n"
TYPED = "new "
FAR = 1000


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


def _edit(window, virtual: str) -> None:
    window._viewer.trust.trust_file(virtual)
    window._open_file(virtual)
    window._set_mode(MODE_EDITING)
    QApplication.processEvents()
    QTest.keyClicks(window._viewer_page.editor(), TYPED)
    QApplication.processEvents()


def _drop(target, virtual: str, point: QPointF) -> QDropEvent:
    mime = file_mime(virtual)
    event = QDropEvent(
        point,
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    target.dropEvent(event)
    QApplication.processEvents()
    return event


def _chat_point(window) -> QPointF:
    return QPointF(window._column.geometry().center())


def _mouse(kind: QEvent.Type, point: QPointF) -> QMouseEvent:
    return QMouseEvent(
        kind,
        point,
        point,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPointingDevice.primaryPointingDevice(),
    )


def _two_unsaved(window) -> None:
    _edit(window, FIRST_VIRTUAL)
    _edit(window, SECOND_VIRTUAL)
    window._close_viewer()
    QApplication.processEvents()


def test_drop_below_the_last_item_moves_it_to_the_end(window) -> None:
    _two_unsaved(window)
    dock = window._unsaved_dock
    assert window._unsaved.unsaved() == [FIRST_VIRTUAL, SECOND_VIRTUAL]
    below = QPointF(dock.width() / 2, dock.height())
    _drop(dock, FIRST_VIRTUAL, below)
    assert window._unsaved.unsaved() == [SECOND_VIRTUAL, FIRST_VIRTUAL]
    assert [item.virtual for item in dock.items()] == [SECOND_VIRTUAL, FIRST_VIRTUAL]


def test_drop_indicator_follows_the_pointer_and_clears(window) -> None:
    _two_unsaved(window)
    dock = window._unsaved_dock
    assert dock.drop_index_at(0) == 0
    assert dock.drop_index_at(dock.height()) == 2
    assert dock.drop_index() is None


def test_tree_file_dropped_on_the_chat_adds_one_attachment(window) -> None:
    _drop(window, FIRST_VIRTUAL, _chat_point(window))
    assert len(window._pending) == 1
    _drop(window, FIRST_VIRTUAL, _chat_point(window))
    assert len(window._pending) == 1
    _drop(window, SECOND_VIRTUAL, _chat_point(window))
    assert len(window._pending) == 2
    assert not window._composer._highlight


def test_a_folder_drop_is_ignored(window) -> None:
    _drop(window, DATA_ROOT, _chat_point(window))
    assert window._pending == []


def test_dropping_outside_the_chat_is_ignored(window) -> None:
    _drop(window, FIRST_VIRTUAL, QPointF(1, 1))
    assert window._pending == []


def test_modified_dock_item_attaches_the_edited_text(window) -> None:
    _edit(window, FIRST_VIRTUAL)
    window._close_viewer()
    QApplication.processEvents()
    _drop(window, FIRST_VIRTUAL, _chat_point(window))
    assert len(window._pending) == 1
    _virtual, host = window._chat.store.resolve(window._pending[0])
    assert Path(host).read_text(encoding="utf-8") == TYPED + ORIGINAL
    _disk_virtual, disk = window._chat.store.resolve(FIRST_VIRTUAL)
    assert Path(disk).read_text(encoding="utf-8") == ORIGINAL
    labels = [label.text() for label in window._chips.findChildren(QLabel)]
    tips = [tile.toolTip() for tile in window._chips.findChildren(QLabel)]
    assert all(str(Path(disk).parent) not in text for text in labels + tips)


def test_no_attach_while_a_file_covers_the_chat(window) -> None:
    _edit(window, FIRST_VIRTUAL)
    _edit(window, SECOND_VIRTUAL)
    _drop(window, FIRST_VIRTUAL, _chat_point(window))
    assert window._pending == []
    _drop(window._unsaved_dock, FIRST_VIRTUAL, QPointF(1, 1))
    assert window._pending == []


def test_a_press_without_travel_still_opens_the_file(window, monkeypatch) -> None:
    started: list[str] = []
    monkeypatch.setattr(
        unsaved_dock, "start_file_drag", lambda _src, virtual: started.append(virtual)
    )
    _edit(window, FIRST_VIRTUAL)
    window._close_viewer()
    QApplication.processEvents()
    item = window._unsaved_dock.items()[0]
    QTest.mouseClick(item, Qt.MouseButton.LeftButton)
    assert started == []
    assert window._viewer.open_file.virtual == FIRST_VIRTUAL


def test_travel_starts_a_drag_and_does_not_open(window, monkeypatch) -> None:
    started: list[str] = []
    monkeypatch.setattr(
        unsaved_dock, "start_file_drag", lambda _src, virtual: started.append(virtual)
    )
    _edit(window, FIRST_VIRTUAL)
    window._close_viewer()
    QApplication.processEvents()
    item = window._unsaved_dock.items()[0]
    start = QPointF(item.width() / 2, item.height() / 2)
    QApplication.sendEvent(item, _mouse(QEvent.Type.MouseButtonPress, start))
    far = QPointF(start.x(), start.y() + FAR)
    QApplication.sendEvent(item, _mouse(QEvent.Type.MouseMove, far))
    QApplication.sendEvent(item, _mouse(QEvent.Type.MouseButtonRelease, far))
    assert started == [FIRST_VIRTUAL]
    assert not window._viewer_shown


def test_tree_file_drag_needs_travel_and_roots_never_drag(
    window, monkeypatch
) -> None:
    started: list[str] = []
    monkeypatch.setattr(
        file_tree_rows,
        "start_tree_drag",
        lambda _src, virtual, _is_dir: started.append(virtual),
    )
    window._files_panel.reveal(FIRST_VIRTUAL)
    QApplication.processEvents()
    row = window._files_panel.node(FIRST_VIRTUAL).row
    start = QPointF(row.width() / 2, row.height() / 2)
    far = QPointF(start.x(), start.y() + FAR)
    QApplication.sendEvent(row, _mouse(QEvent.Type.MouseButtonPress, start))
    QApplication.sendEvent(row, _mouse(QEvent.Type.MouseMove, far))
    QApplication.sendEvent(row, _mouse(QEvent.Type.MouseButtonRelease, far))
    assert started == [FIRST_VIRTUAL]
    assert not window._viewer_shown
    folder = window._files_panel.node(DATA_ROOT).row
    QApplication.sendEvent(folder, _mouse(QEvent.Type.MouseMove, far))
    assert started == [FIRST_VIRTUAL]
