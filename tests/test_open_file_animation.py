"""An open file plays its change on the surface that is visible."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from agent_project.consts import SECTION_FILES
from agent_project.files.save import emit_file_changed, file_changes
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui import motion
from agent_project.gui.markdown_blocks import lay_out, plan_change

DATA_ROOT = "/data"
NOTE = f"{DATA_ROOT}/note.txt"
PAGE = f"{DATA_ROOT}/page.md"
TEXT = "alpha\nbeta gamma\ndelta\n"
TEXT_NEW = "alpha\nbeta delta\nepsilon\ndelta\n"
PAGE_TEXT = "# Title\n\nfirst paragraph\n\n- one\n- two\n\nlast paragraph\n"
PAGE_NEW = "# Title\n\nfirst paragraph\n\n- one\n- three\n- four\n\nlast paragraph\n"
FONT_WIDTH = 400


@pytest.fixture(autouse=True)
def _quiet_changes():
    file_changes().clear()
    yield
    file_changes().clear()
    motion.set_enabled(False)
    motion.set_reduce_motion(False)


@pytest.fixture
def window(make_window):
    window = make_window()
    host = Path(window._chat.store.resolve(DATA_ROOT)[1])
    (host / "note.txt").write_text(TEXT, encoding="utf-8")
    (host / "page.md").write_text(PAGE_TEXT, encoding="utf-8")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


def _open(window, virtual: str, editing: bool = False):
    window._viewer.trust.trust_file(virtual)
    window._open_file(virtual)
    if editing:
        window._set_mode(MODE_EDITING)
    QApplication.processEvents()


def _write(window, virtual: str, text: str) -> None:
    host = Path(window._chat.store.resolve(virtual)[1])
    host.write_text(text, encoding="utf-8")
    emit_file_changed(virtual)
    QApplication.processEvents()


def _label_text(window) -> str:
    labels = window._viewer_page.findChildren(QLabel)
    return " ".join(label.text() for label in labels)


def test_editing_plays_a_change_with_motion_on(window) -> None:
    _open(window, NOTE, editing=True)
    motion.set_enabled(True)
    _write(window, NOTE, TEXT_NEW)
    page = window._viewer_page
    assert page.editor().toPlainText() == TEXT_NEW
    assert page.live_running()
    page._live._overlay.set_time(150)
    assert not page._live._overlay.grab().isNull()
    page._live.finish()
    assert page.editor().extraSelections() == []


def test_plain_reading_plays_a_change_with_motion_on(window) -> None:
    _open(window, NOTE)
    motion.set_enabled(True)
    _write(window, NOTE, TEXT_NEW)
    assert window._viewer_page.live_running()


def test_markdown_reading_plays_the_changed_blocks(window) -> None:
    _open(window, PAGE)
    motion.set_enabled(True)
    _write(window, PAGE, PAGE_NEW)
    page = window._viewer_page
    assert "four" in _label_text(window)
    assert page.live_running()
    overlay = page._markdown_live._overlay
    for milliseconds in (0, 100, 300, 600, 900):
        overlay.set_time(milliseconds)
        assert not overlay.grab().isNull()
    page._markdown_live.finish()
    assert not page.live_running()
    label = page.body().widget()
    assert label.graphicsEffect() is None
    assert "four" in label.text()


def test_reduced_motion_creates_no_animation_in_editing(window) -> None:
    _open(window, NOTE, editing=True)
    motion.set_enabled(True)
    motion.set_reduce_motion(True)
    _write(window, NOTE, TEXT_NEW)
    assert not window._viewer_page.live_running()
    assert window._viewer_page.editor().toPlainText() == TEXT_NEW


def test_reduced_motion_creates_no_animation_in_markdown_reading(window) -> None:
    _open(window, PAGE)
    motion.set_enabled(True)
    motion.set_reduce_motion(True)
    _write(window, PAGE, PAGE_NEW)
    page = window._viewer_page
    assert not page.live_running()
    assert page._markdown_live._overlay is None
    assert page.body().widget().graphicsEffect() is None
    assert "four" in _label_text(window)


def test_unsaved_edits_get_the_choice_and_are_not_animated_over(window) -> None:
    _open(window, NOTE, editing=True)
    editor = window._viewer_page.editor()
    QTest.keyClicks(editor, "mine ")
    motion.set_enabled(True)
    _write(window, NOTE, TEXT_NEW)
    assert window._viewer_page.conflict_bar.isVisible()
    assert editor.toPlainText() == "mine " + TEXT
    assert not window._viewer_page.live_running()


def test_the_block_plan_names_new_and_removed_blocks(qapp) -> None:
    font = QApplication.font()
    old = lay_out(PAGE_TEXT, font, FONT_WIDTH)
    new = lay_out(PAGE_NEW, font, FONT_WIDTH)
    plan = plan_change(old, new)
    fresh = [item.block.text for item in plan.placed if item.fresh]
    assert fresh == ["three", "four"]
    assert [block.text for block in plan.removed] == ["two"]
    assert plan_change(old, old).changed() is False
