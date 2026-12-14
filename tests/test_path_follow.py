"""An open file and its unsaved edits follow a rename, a move, and a delete."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from agent_project.consts import DELETE_PERMANENT, SECTION_FILES
from agent_project.files.ops import OP_OK, FileOps
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui.unsaved_dock import DOCK_DELETED
from agent_project.gui.viewer_consts import FILE_DELETED

DATA_ROOT = "/data"
ORIGINAL = "one\ntwo\n"
TYPED = "kept "


def _window(make_window):
    window = make_window()
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    window._viewer.trust.trust_path(DATA_ROOT)
    return window


def _edit(window, virtual: str) -> None:
    window._open_file(virtual)
    window._set_mode(MODE_EDITING)
    QApplication.processEvents()
    editor = window._viewer_page.editor()
    editor.setFocus()
    editor.insertPlainText(TYPED)
    QApplication.processEvents()


def test_renaming_the_open_file_keeps_the_buffer_and_the_name(make_window, tmp_path):
    window = _window(make_window)
    virtual = f"{DATA_ROOT}/a.txt"
    host = Path(window._chat.store.resolve(DATA_ROOT)[1])
    (host / "a.txt").write_text(ORIGINAL, encoding="utf-8")
    window._files_panel.reload()
    _edit(window, virtual)
    ops = FileOps(window._chat.store, None, window._viewer.trust)
    renamed = ops.rename(virtual, "b.txt")
    assert renamed.status == OP_OK
    assert window._viewer.open_file.virtual == f"{DATA_ROOT}/b.txt"
    assert window._viewer.open_file.name == "b.txt"
    assert window._topbar.model_pill.text().startswith("b.txt")
    buffer = window._unsaved.get(f"{DATA_ROOT}/b.txt")
    assert buffer is not None
    assert TYPED in buffer.current
    assert window._unsaved.get(virtual) is None


def test_moving_a_folder_updates_the_dock_path(make_window):
    window = _window(make_window)
    host = Path(window._chat.store.resolve(DATA_ROOT)[1])
    folder = host / "docs"
    folder.mkdir()
    (folder / "a.txt").write_text(ORIGINAL, encoding="utf-8")
    window._files_panel.reload()
    virtual = f"{DATA_ROOT}/docs/a.txt"
    _edit(window, virtual)
    window._close_viewer()
    QApplication.processEvents()
    ops = FileOps(window._chat.store, None, window._viewer.trust)
    renamed = ops.rename(f"{DATA_ROOT}/docs", "papers")
    assert renamed.status == OP_OK
    paths = [item.virtual for item in window._unsaved_dock.items()]
    assert paths == [f"{DATA_ROOT}/papers/a.txt"]
    assert TYPED in window._unsaved.get(paths[0]).current


def test_deleting_an_unsaved_open_file_keeps_it_marked(make_window):
    window = _window(make_window)
    host = Path(window._chat.store.resolve(DATA_ROOT)[1])
    (host / "a.txt").write_text(ORIGINAL, encoding="utf-8")
    window._files_panel.reload()
    virtual = f"{DATA_ROOT}/a.txt"
    _edit(window, virtual)
    ops = FileOps(window._chat.store, None, window._viewer.trust)
    removed = ops.delete(virtual)
    assert removed.status == DELETE_PERMANENT
    assert window._viewer_shown
    items = window._unsaved_dock.items()
    assert [item.virtual for item in items] == [virtual]
    assert items[0].deleted
    assert DOCK_DELETED in items[0].toolTip()
    assert window._toast.text() != FILE_DELETED
