"""Dragging tree items: move, cross-root copy then delete, conflicts, rules, hover."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.ops import (
    CANCELLED_MESSAGE,
    OP_CANCELLED,
    OP_OK,
    OP_UNSUPPORTED,
    UNSUPPORTED_MESSAGE,
    FileOps,
    OpResult,
)
from agent_project.gui import file_tree_dialogs, file_tree_transfer
from agent_project.gui.file_drag import dragged_file, file_mime, tree_mime
from agent_project.gui.file_tree_consts import EXPAND_HOVER_MS
from agent_project.gui.file_tree_transfer import ProgressDialog, run_with_progress

PHONE = "dev-1"
HOME = "/device/dev-1/home"
DATA = "/data"
NOTES = "/notes"
FILE = "a.txt"
BOX = "box"
DOCS = "docs"
INNER = "sub"
ORIGIN = QPointF(1, 1)
COPY_KEYS = Qt.KeyboardModifier.AltModifier
NO_KEYS = Qt.KeyboardModifier.NoModifier


@pytest.fixture
def hub(tmp_path: Path):
    backend = MockBackend()
    made = DeviceHub(backend, tmp_path / "devices.json")
    made.backend = backend
    made.discover(1)
    made.pair(PHONE, MOCK_CODE)
    made.connect(PHONE)
    yield made
    made.close()


@pytest.fixture
def window(make_window, hub, monkeypatch):
    monkeypatch.setattr("agent_project.gui.app.device_hub", lambda: hub)
    window = make_window()
    store = window._chat.store
    data = Path(store.resolve(DATA)[1])
    notes = Path(store.resolve(NOTES)[1])
    (data / BOX).mkdir(exist_ok=True)
    (data / DOCS / INNER).mkdir(parents=True, exist_ok=True)
    (data / FILE).write_text("data")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    window._data, window._notes = data, notes
    for root in (DATA, NOTES, HOME):
        window._viewer.trust.trust_path(root)
    panel = window._dock.page(SECTION_FILES)
    for root in (DATA, NOTES, HOME):
        panel.expand(panel.node(root))
    return window


def _panel(window):
    return window._dock.page(SECTION_FILES)


def _row(window, virtual: str):
    return _panel(window).node(virtual).row


def _drag(row, virtual: str, *, is_dir: bool, keys=NO_KEYS, kind=QDragEnterEvent):
    mime = tree_mime(virtual, is_dir)
    event = kind(
        QPoint(1, 1),
        Qt.DropAction.MoveAction | Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        keys,
    )
    QApplication.sendEvent(row, event)
    return event


def _drop(row, virtual: str, *, is_dir: bool = False, keys=NO_KEYS):
    mime = tree_mime(virtual, is_dir)
    event = QDropEvent(
        ORIGIN,
        Qt.DropAction.MoveAction | Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        keys,
    )
    QApplication.sendEvent(row, event)
    return event


def _answer(monkeypatch, *choices: str) -> list[str]:
    asked: list[str] = []
    left = list(choices)

    def fake(_parent, title, _text, _buttons) -> str:
        asked.append(title)
        return left.pop(0)

    monkeypatch.setattr(file_tree_dialogs, "ask", fake)
    return asked


def _no_progress(monkeypatch) -> list[str]:
    shown: list[str] = []

    def fake(_parent, text, work, _cancel) -> OpResult:
        shown.append(text)
        return work()

    monkeypatch.setattr(file_tree_transfer, "run_with_progress", fake)
    return shown


def test_a_drop_on_a_folder_moves_inside_the_same_root(window) -> None:
    panel = _panel(window)
    target = _row(window, f"{DATA}/{BOX}")
    source = f"{DATA}/{FILE}"
    entered = _drag(target, source, is_dir=False)
    assert entered.isAccepted()
    assert target.drop_target
    _drop(target, source)
    assert not target.drop_target
    panel.drop().run_pending()
    assert (window._data / BOX / FILE).read_text() == "data"
    assert not (window._data / FILE).exists()
    assert panel.selected_path() == f"{DATA}/{BOX}/{FILE}"


def test_cross_root_copies_then_deletes_the_original(window, monkeypatch) -> None:
    shown = _no_progress(monkeypatch)
    result = _panel(window).drop()._transfer.run(f"{DATA}/{FILE}", NOTES, copy=False)
    assert result.status == OP_OK
    assert (window._notes / FILE).read_text() == "data"
    assert not (window._data / FILE).exists()
    assert shown == []


@pytest.mark.parametrize(
    ("choice", "kept"), [("keep", "a copy.txt"), ("replace", FILE), ("cancel", "")]
)
def test_a_cross_root_conflict_asks_and_cancel_keeps_the_source(
    window, monkeypatch, choice: str, kept: str
) -> None:
    (window._notes / FILE).write_text("old")
    asked = _answer(monkeypatch, choice)
    result = _panel(window).drop()._transfer.run(f"{DATA}/{FILE}", NOTES, copy=False)
    assert len(asked) == 1
    if choice == "cancel":
        assert result.status == OP_CANCELLED
        assert (window._data / FILE).exists()
        assert (window._notes / FILE).read_text() == "old"
        assert sorted(p.name for p in window._notes.iterdir()) == [FILE]
        return
    assert not (window._data / FILE).exists()
    assert (window._notes / kept).read_text() == "data"
    if choice == "keep":
        assert (window._notes / FILE).read_text() == "old"


def test_cancelling_a_slow_transfer_before_the_delete_keeps_the_source(
    window, monkeypatch
) -> None:
    def fake(_parent, _text, work, cancel: threading.Event) -> OpResult:
        result = work()
        cancel.set()
        return result

    monkeypatch.setattr(file_tree_transfer, "run_with_progress", fake)
    monkeypatch.setattr(file_tree_transfer, "_is_large", lambda _tree, _path: True)
    notices: list[str] = []
    window._toast.show_message = notices.append
    result = _panel(window).drop()._transfer.run(f"{DATA}/{FILE}", NOTES, copy=False)
    assert result.status == OP_CANCELLED
    assert result.message != CANCELLED_MESSAGE
    assert (window._data / FILE).exists()
    assert notices == [result.message]


def test_a_device_move_shows_progress_and_local_to_device_is_refused(
    window, hub, monkeypatch
) -> None:
    shown = _no_progress(monkeypatch)
    notices: list[str] = []
    window._toast.show_message = notices.append
    transfer = _panel(window).drop()._transfer
    ops = FileOps(window._chat.store, hub, window._viewer.trust)
    assert ops.create_folder(HOME, BOX).status == OP_OK
    moved = transfer.run(f"{HOME}/note.txt", f"{HOME}/{BOX}", copy=False)
    assert moved.status == OP_OK
    assert "/home/box/note.txt" in hub.backend.files
    assert "/home/note.txt" not in hub.backend.files
    assert shown
    shown.clear()
    refused = transfer.run(f"{DATA}/{FILE}", HOME, copy=False)
    assert refused.status == OP_UNSUPPORTED
    assert notices == [UNSUPPORTED_MESSAGE]
    assert (window._data / FILE).exists()


def test_a_folder_cannot_go_into_itself_a_child_a_file_or_its_parent(window) -> None:
    panel = _panel(window)
    docs = f"{DATA}/{DOCS}"
    panel.expand(panel.node(docs))
    drop = panel.drop()
    assert not drop.can_drop(docs, _row(window, docs))
    assert not drop.can_drop(docs, _row(window, f"{docs}/{INNER}"))
    assert not drop.can_drop(docs, _row(window, f"{DATA}/{FILE}"))
    assert not drop.can_drop(f"{DATA}/{FILE}", _row(window, DATA))
    assert not drop.can_drop(DATA, _row(window, NOTES))
    assert drop.can_drop(docs, _row(window, f"{DATA}/{BOX}"))
    assert drop.can_drop(docs, _row(window, NOTES))
    child = _row(window, f"{docs}/{INNER}")
    event = _drag(child, docs, is_dir=True)
    assert not event.isAccepted()
    assert not child.drop_target
    _drop(child, docs, is_dir=True)
    panel.drop().run_pending()
    assert (window._data / DOCS / INNER).is_dir()
    assert (window._data / DOCS).is_dir()


def test_hovering_a_collapsed_folder_expands_it_after_the_hover_delay(window) -> None:
    panel = _panel(window)
    docs = f"{DATA}/{DOCS}"
    node = panel.node(docs)
    assert not node.expanded
    _drag(node.row, f"{DATA}/{FILE}", is_dir=False)
    timer = panel.drop().expand_timer
    assert timer.isActive()
    assert timer.interval() == EXPAND_HOVER_MS
    timer.timeout.emit()
    assert node.expanded
    leave = QDragLeaveEvent()
    QApplication.sendEvent(node.row, leave)
    assert not node.row.drop_target
    assert not timer.isActive()


def test_option_drop_copies_and_keeps_the_original(window) -> None:
    panel = _panel(window)
    target = _row(window, f"{DATA}/{BOX}")
    source = f"{DATA}/{FILE}"
    _drag(target, source, is_dir=False, keys=COPY_KEYS)
    _drop(target, source, keys=COPY_KEYS)
    panel.drop().run_pending()
    assert (window._data / BOX / FILE).read_text() == "data"
    assert (window._data / FILE).exists()


def test_a_tree_file_still_carries_the_chat_mime_and_a_folder_does_not(qapp) -> None:
    assert dragged_file(tree_mime(f"{DATA}/{FILE}", False)) == f"{DATA}/{FILE}"
    assert dragged_file(tree_mime(f"{DATA}/{DOCS}", True)) == ""


def test_the_tree_ignores_drags_that_are_not_tree_items(window) -> None:
    row = _row(window, f"{DATA}/{BOX}")
    mime = file_mime(f"{DATA}/{FILE}")
    event = QDragEnterEvent(
        QPoint(1, 1),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        NO_KEYS,
    )
    event.ignore()
    QApplication.sendEvent(row, event)
    assert not row.drop_target
    assert event.type() == QEvent.Type.DragEnter


def test_the_progress_dialog_returns_the_work_result_and_cancel_only_flags(
    qapp,
) -> None:
    cancel = threading.Event()
    done = OpResult(OP_OK, "", "/x")
    assert run_with_progress(None, "Copying", lambda: done, cancel) == done
    dialog = ProgressDialog(None, "Copying", cancel)
    try:
        dialog.cancel_button.click()
        assert cancel.is_set()
        assert not dialog.cancel_button.isEnabled()
    finally:
        dialog.close()
        dialog.deleteLater()


TRASH = "/trash"


def _trash_host(window) -> Path:
    return Path(window._chat.store.resolve(TRASH)[1])


def _stored(window) -> list[str]:
    return sorted(p.name for p in _trash_host(window).iterdir() if p.name != ".info")


@pytest.mark.parametrize("keys", [NO_KEYS, COPY_KEYS])
def test_a_drop_on_the_trash_root_trashes_even_with_option(window, keys) -> None:
    panel = _panel(window)
    target = _row(window, TRASH)
    source = f"{DATA}/{FILE}"
    _drag(target, source, is_dir=False, keys=keys)
    assert target.drop_target
    _drop(target, source, keys=keys)
    assert not target.drop_target
    panel.drop().run_pending()
    assert not (window._data / FILE).exists()
    assert _stored(window) == [FILE]
    assert (_trash_host(window) / FILE).read_text() == "data"


def test_a_drop_on_a_folder_inside_trash_also_trashes(window) -> None:
    panel = _panel(window)
    ops = FileOps(window._chat.store, None, window._viewer.trust)
    assert ops.trash(f"{DATA}/{BOX}").status == OP_OK
    panel.refresh()
    panel.expand(panel.node(TRASH))
    target = _row(window, f"{TRASH}/{BOX}")
    source = f"{DATA}/{FILE}"
    _drag(target, source, is_dir=False)
    _drop(target, source, keys=COPY_KEYS)
    panel.drop().run_pending()
    assert not (window._data / FILE).exists()
    assert _stored(window) == [FILE, BOX]


def test_dragging_out_of_trash_restores_it_with_a_move(window) -> None:
    panel = _panel(window)
    ops = FileOps(window._chat.store, None, window._viewer.trust)
    assert ops.trash(f"{DATA}/{FILE}").status == OP_OK
    window._viewer.trust.trust_path(TRASH)
    panel.refresh()
    panel.expand(panel.node(TRASH))
    target = _row(window, NOTES)
    source = f"{TRASH}/{FILE}"
    _drag(target, source, is_dir=False)
    _drop(target, source)
    panel.drop().run_pending()
    assert (window._notes / FILE).read_text() == "data"
    assert _stored(window) == []


def test_a_trash_item_is_not_dropped_on_trash_again(window) -> None:
    panel = _panel(window)
    ops = FileOps(window._chat.store, None, window._viewer.trust)
    assert ops.trash(f"{DATA}/{FILE}").status == OP_OK
    assert ops.trash(f"{DATA}/{BOX}").status == OP_OK
    panel.refresh()
    panel.expand(panel.node(TRASH))
    target = panel.node(f"{TRASH}/{BOX}").row
    assert not panel.drop().can_drop(f"{TRASH}/{FILE}", target)
