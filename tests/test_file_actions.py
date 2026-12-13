"""While a file is open the composer steps aside for the file quick actions."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui.ui_persistence import UI_LINE_NUMBERS
from agent_project.settings_store import load_ui

DATA_ROOT = "/data"
CODE = "code.txt"
CODE_VIRTUAL = f"{DATA_ROOT}/{CODE}"
NOTE = "note.md"
LINES = ("alpha", "beta", "gamma", "delta")
DRAFT = "half-written question"
COPIED_LINES = 3


@pytest.fixture
def window(make_window, tmp_path: Path):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / CODE).write_text("\n".join(LINES) + "\n", encoding="utf-8")
    (Path(host) / NOTE).write_text("# Title\n", encoding="utf-8")
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


def _open(window, name: str = CODE) -> None:
    window._open_file(f"{DATA_ROOT}/{name}")
    QApplication.processEvents()


def test_opening_a_file_swaps_the_composer_for_the_actions(window) -> None:
    assert window._composer.isVisible()
    assert not window._actions_panel.isVisible()
    _open(window)
    assert window._actions_panel.isVisible()
    assert not window._composer.isVisible()
    assert window._actions_panel.geometry().bottom() == (
        window._composer.geometry().bottom()
    )
    assert window._actions_panel.width() == window._composer.width()


def test_the_draft_and_attachments_survive_a_visit_to_a_file(
    window, tmp_path: Path
) -> None:
    attachment = tmp_path / "paper.txt"
    attachment.write_text("x", encoding="utf-8")
    window._prompt.setPlainText(DRAFT)
    window._pending.append(str(attachment))
    window._refresh_chips()
    _open(window)
    window._viewer_page.back_button.click()
    QApplication.processEvents()
    assert window._composer.isVisible()
    assert not window._actions_panel.isVisible()
    assert window._prompt.toPlainText() == DRAFT
    assert window._pending == [str(attachment)]


def test_line_numbers_default_off_and_the_toggle_shows_the_gutter(window) -> None:
    _open(window)
    button = window._actions_panel.line_numbers_button
    editor = window._viewer_page.editor()
    assert not button.isChecked()
    assert not editor.gutter().isVisible()
    button.click()
    QApplication.processEvents()
    assert button.isChecked()
    assert button.property("primary") is True
    assert editor.gutter().isVisible()
    assert editor.gutter().width() > 0
    button.click()
    assert not editor.gutter().isVisible()
    assert button.property("primary") is False


def test_the_gutter_also_works_in_editing_and_markdown_reading_has_none(
    window,
) -> None:
    window._actions_panel.line_numbers_button.click()
    _open(window)
    window._viewer.trust.trust_file(CODE_VIRTUAL)
    window._set_mode(MODE_EDITING)
    editor = window._viewer_page.editor()
    assert editor.gutter().isVisible()
    _open(window, NOTE)
    assert window._viewer_page.body() is not window._viewer_page.editor()
    assert not window._viewer_page.editor().isVisible()


def test_copying_lines_gives_text_without_numbers(window) -> None:
    window._actions_panel.line_numbers_button.click()
    _open(window)
    editor = window._viewer_page.editor()
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.Start)
    cursor.movePosition(
        QTextCursor.MoveOperation.Down,
        QTextCursor.MoveMode.KeepAnchor,
        COPIED_LINES - 1,
    )
    cursor.movePosition(
        QTextCursor.MoveOperation.EndOfLine, QTextCursor.MoveMode.KeepAnchor
    )
    editor.setTextCursor(cursor)
    clipboard = QApplication.clipboard()
    try:
        editor.copy()
        assert clipboard.text() == "\n".join(LINES[:COPIED_LINES])
    finally:
        clipboard.clear()


def test_line_numbers_choice_is_saved_and_restored(window, make_window) -> None:
    window._actions_panel.line_numbers_button.click()
    assert load_ui().get(UI_LINE_NUMBERS) is True
    again = make_window()
    assert again._actions_panel.line_numbers_button.isChecked()
    window._actions_panel.line_numbers_button.click()
    assert load_ui().get(UI_LINE_NUMBERS) is False
