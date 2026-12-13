"""The open file follows outside writes: a pure diff, a played change, a choice."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.files.diff import (
    KIND_DELETE,
    KIND_INSERT,
    KIND_LINE_ADD,
    KIND_LINE_REMOVE,
    KIND_REPLACE,
    MAX_CHANGED_LINES,
    diff_text,
    line_changes,
)
from agent_project.files.save import emit_file_changed, file_changes
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui import motion

DATA_ROOT = "/data"
NOTE = "note.txt"
NOTE_VIRTUAL = f"{DATA_ROOT}/{NOTE}"
ORIGINAL = "alpha\nbeta gamma\ndelta\n"
TYPED = "mine "
AGENT = "alpha\nbeta gamma\ndelta\nepsilon\n"


@pytest.fixture(autouse=True)
def _quiet_changes():
    file_changes().clear()
    yield
    file_changes().clear()


@pytest.fixture
def window(make_window):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / NOTE).write_text(ORIGINAL, encoding="utf-8")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


def _kinds(old: str, new: str) -> list[str]:
    spans = diff_text(old, new)
    assert spans is not None
    return [span.kind for span in spans]


def _open(window, editing: bool = False):
    window._viewer.trust.trust_file(NOTE_VIRTUAL)
    window._open_file(NOTE_VIRTUAL)
    if editing:
        window._set_mode(MODE_EDITING)
    QApplication.processEvents()
    return window._viewer_page.editor()


def _outside_write(window, text: str) -> None:
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / NOTE).write_text(text, encoding="utf-8")
    emit_file_changed(NOTE_VIRTUAL)
    QApplication.processEvents()


def test_diff_names_deletion_replacement_and_insertion() -> None:
    assert _kinds("one two three\n", "one three\n") == [KIND_DELETE]
    assert _kinds("one two three\n", "one 2 three\n") == [KIND_REPLACE]
    assert _kinds("one three\n", "one two three\n") == [KIND_INSERT]


def test_diff_names_a_removed_line_and_an_added_line() -> None:
    assert _kinds("a\nb\nc\n", "a\nc\n") == [KIND_LINE_REMOVE]
    assert _kinds("a\nc\n", "a\nb\nc\n") == [KIND_LINE_ADD]
    removed = diff_text("a\nb\nc\n", "a\nc\n")[0]
    assert "a\nb\nc\n"[removed.old_start : removed.old_end] == "b\n"


def test_diff_offsets_rebuild_the_new_text() -> None:
    old, new = "x one two\ny\n", "x 1 two three\nz\ny\n"
    text = old
    for span in reversed(diff_text(old, new)):
        text = (
            text[: span.old_start]
            + new[span.new_start : span.new_end]
            + text[span.old_end :]
        )
    assert text == new


def test_a_diff_above_the_cap_is_left_to_the_caller() -> None:
    many = "".join(f"line {number}\n" for number in range(MAX_CHANGED_LINES + 1))
    assert diff_text("", many) is None
    assert diff_text("", many[: len(many) // 2]) is not None
    assert [change.kind for change in line_changes("a\nb\n", "a\nc\n")] == [
        KIND_LINE_REMOVE,
        KIND_LINE_ADD,
    ]


def test_a_clean_buffer_follows_an_outside_write_and_adopts_it(window) -> None:
    editor = _open(window)
    _outside_write(window, AGENT)
    assert editor.toPlainText() == AGENT
    assert window._viewer.open_file.modified is False
    assert not window._viewer_page.conflict_bar.isVisible()
    assert window._file_watch.poll() is False
    editor.undo()
    assert editor.toPlainText() == ORIGINAL


def test_unsaved_edits_get_a_choice_and_the_buffer_is_left_alone(window) -> None:
    editor = _open(window, editing=True)
    QTest.keyClicks(editor, TYPED)
    _outside_write(window, AGENT)
    assert window._viewer_page.conflict_bar.isVisible()
    assert editor.toPlainText() == TYPED + ORIGINAL
    assert window._viewer.open_file.modified is True
    window._viewer_page.conflict_bar.diff_button.click()
    assert window._viewer_page.conflict_bar.diff_view.toPlainText()
    assert editor.toPlainText() == TYPED + ORIGINAL
    assert window._viewer_page.conflict_bar.isVisible()


def test_keep_my_edits_leaves_the_buffer_and_allows_a_later_save(window) -> None:
    editor = _open(window, editing=True)
    QTest.keyClicks(editor, TYPED)
    _outside_write(window, AGENT)
    window._viewer_page.conflict_bar.keep_button.click()
    assert not window._viewer_page.conflict_bar.isVisible()
    assert editor.toPlainText() == TYPED + ORIGINAL
    assert window._viewer.open_file.modified is True
    window._save_open_file()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    assert (Path(host) / NOTE).read_text(encoding="utf-8") == TYPED + ORIGINAL


def test_load_agent_version_keeps_my_buffer_on_the_undo_stack(window) -> None:
    editor = _open(window, editing=True)
    QTest.keyClicks(editor, TYPED)
    _outside_write(window, AGENT)
    window._viewer_page.conflict_bar.load_button.click()
    assert editor.toPlainText() == AGENT
    assert window._viewer.open_file.modified is False
    assert not window._viewer_page.conflict_bar.isVisible()
    assert window._file_watch.poll() is False
    editor.undo()
    assert editor.toPlainText() == TYPED + ORIGINAL


def test_a_viewer_save_is_not_an_outside_change(window) -> None:
    editor = _open(window, editing=True)
    QTest.keyClicks(editor, TYPED)
    window._save_open_file()
    assert window._file_watch.poll() is False
    assert not window._viewer_page.conflict_bar.isVisible()
    assert editor.toPlainText() == TYPED + ORIGINAL


def test_the_poll_timer_runs_only_while_a_file_is_open(window) -> None:
    assert not window._watch_timer.isActive()
    _open(window)
    assert window._watch_timer.isActive()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / NOTE).write_text(AGENT, encoding="utf-8")
    window._poll_open_file()
    QApplication.processEvents()
    assert window._viewer_page.editor().toPlainText() == AGENT
    window._viewer_page.back_button.click()
    assert not window._watch_timer.isActive()


def test_reduced_motion_applies_the_text_with_no_animation(window) -> None:
    editor = _open(window)
    motion.set_enabled(True)
    motion.set_reduce_motion(True)
    try:
        _outside_write(window, AGENT)
        assert motion.is_still()
        assert not window._viewer_page.live_running()
        assert editor.toPlainText() == AGENT
    finally:
        motion.set_reduce_motion(False)
        motion.set_enabled(False)


def test_a_change_plays_and_then_the_real_text_returns(window) -> None:
    editor = _open(window)
    motion.set_enabled(True)
    try:
        _outside_write(window, "alpha\nbeta delta\nepsilon\ndelta\n")
        assert editor.toPlainText() == "alpha\nbeta delta\nepsilon\ndelta\n"
        assert window._viewer_page.live_running()
        overlay = window._viewer_page._live._overlay
        for milliseconds in (0, 100, 300, 600, 900):
            overlay.set_time(milliseconds)
            assert not overlay.grab().isNull()
        window._viewer_page._live.finish()
        assert not window._viewer_page.live_running()
        assert editor.extraSelections() == []
    finally:
        motion.set_enabled(False)


def test_a_huge_diff_just_replaces_the_text(window) -> None:
    editor = _open(window)
    motion.set_enabled(True)
    try:
        many = "".join(f"row {number}\n" for number in range(MAX_CHANGED_LINES * 2))
        _outside_write(window, many)
        assert editor.toPlainText() == many
        assert not window._viewer_page.live_running()
    finally:
        motion.set_enabled(False)


def test_the_caret_stays_inside_the_document_after_an_update(window) -> None:
    editor = _open(window, editing=True)
    editor.moveCursor(QTextCursor.MoveOperation.End)
    _outside_write(window, "alpha\n")
    assert editor.toPlainText() == "alpha\n"
    assert editor.textCursor().position() <= len("alpha\n")
    assert editor.textCursor().anchor() <= len("alpha\n")
