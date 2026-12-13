"""Typing in Reading mode pulses the mode button and shows a hint."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import MODE_EDITING
from agent_project.gui import motion
from agent_project.gui.theme import pill_radius
from agent_project.gui.viewer_consts import MODE_HINT_MS, MODE_HINT_TEXT

DATA_ROOT = "/data"
NOTE = f"{DATA_ROOT}/note.txt"
PAGE = f"{DATA_ROOT}/page.md"
COPY_MODIFIER = Qt.KeyboardModifier.ControlModifier
_AFTER_FADE_MS = 400


@pytest.fixture
def window(make_window):
    window = make_window()
    host = Path(window._chat.store.resolve(DATA_ROOT)[1])
    (host / "note.txt").write_text("alpha\nbeta\n", encoding="utf-8")
    (host / "page.md").write_text("# Title\n\ntext\n", encoding="utf-8")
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
    page = window._viewer_page
    return page.editor() if page.body() is page.editor() else page.body().widget()


def _hint(window):
    return window._mode_hint


def test_typing_in_plain_reading_pulses_and_shows_the_hint(window) -> None:
    target = _open(window, NOTE)
    motion.set_enabled(True)
    QTest.keyClick(target, Qt.Key.Key_X)
    hint = _hint(window)
    assert hint.active()
    assert hint.isVisible()
    assert hint.text() == MODE_HINT_TEXT
    assert hint.pulse_animation is not None
    pill = window._topbar.mode_pill
    hint.pulse_animation.setCurrentTime(hint.pulse_animation.duration() // 4)
    assert pill.pulse_level() > 0
    assert (
        hint.geometry().top()
        >= window._topbar.mode_pill.mapTo(window, pill.rect().bottomLeft()).y()
    )


def test_typing_in_markdown_reading_shows_the_hint(window) -> None:
    label = _open(window, PAGE)
    label.setFocus()
    QTest.keyClick(label, Qt.Key.Key_X)
    assert _hint(window).active()


@pytest.mark.parametrize("key", [Qt.Key.Key_Backspace, Qt.Key.Key_Delete, Qt.Key.Key_Q])
def test_edit_keys_trigger_the_hint(window, key) -> None:
    target = _open(window, NOTE)
    QTest.keyClick(target, key)
    assert _hint(window).active()


def test_paste_and_cut_trigger_the_hint(window) -> None:
    target = _open(window, NOTE)
    QTest.keyClick(target, Qt.Key.Key_V, COPY_MODIFIER)
    assert _hint(window).active()
    _hint(window).dismiss()
    QTest.keyClick(target, Qt.Key.Key_X, COPY_MODIFIER)
    assert _hint(window).active()


@pytest.mark.parametrize(
    ("key", "modifier"),
    [
        (Qt.Key.Key_C, COPY_MODIFIER),
        (Qt.Key.Key_F, COPY_MODIFIER),
        (Qt.Key.Key_A, COPY_MODIFIER),
        (Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier),
        (Qt.Key.Key_PageDown, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier),
    ],
)
def test_navigation_selection_and_copy_do_nothing(window, key, modifier) -> None:
    motion.set_enabled(True)
    target = _open(window, NOTE)
    QTest.keyClick(target, key, modifier)
    assert not _hint(window).active()
    assert not _hint(window).isVisible()
    assert _hint(window).pulse_animation is None


def test_editing_mode_never_shows_the_hint(window) -> None:
    target = _open(window, NOTE, editing=True)
    QTest.keyClick(target, Qt.Key.Key_X)
    assert not _hint(window).active()


def test_reduced_motion_highlights_the_button_and_still_shows_the_hint(
    window,
) -> None:
    motion.set_enabled(True)
    motion.set_reduce_motion(True)
    target = _open(window, NOTE)
    QTest.keyClick(target, Qt.Key.Key_X)
    hint = _hint(window)
    assert hint.active()
    assert hint.isVisible()
    assert hint.pulse_animation is None
    assert window._topbar.mode_pill.highlighted()
    hint.dismiss()
    assert not window._topbar.mode_pill.highlighted()


def test_a_held_key_does_not_restart_the_hint(window) -> None:
    motion.set_enabled(True)
    target = _open(window, NOTE)
    QTest.keyClick(target, Qt.Key.Key_X)
    first = _hint(window).pulse_animation
    assert first is not None
    for _ in range(5):
        QApplication.sendEvent(
            target,
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_X,
                Qt.KeyboardModifier.NoModifier,
                "x",
                True,
            ),
        )
        QTest.keyClick(target, Qt.Key.Key_Y)
    assert _hint(window).pulse_animation is first


def test_clicking_the_hint_dismisses_it_and_switches_to_editing(window) -> None:
    target = _open(window, NOTE)
    QTest.keyClick(target, Qt.Key.Key_X)
    QTest.mouseClick(_hint(window), Qt.MouseButton.LeftButton)
    assert not _hint(window).active()
    assert window._viewer.open_file.mode == MODE_EDITING


def test_the_hint_fades_after_its_time(window) -> None:
    target = _open(window, NOTE)
    QTest.keyClick(target, Qt.Key.Key_X)
    QTest.qWait(MODE_HINT_MS + _AFTER_FADE_MS)
    assert not _hint(window).active()
    assert not _hint(window).isVisible()


def test_the_hint_is_a_full_pill(window) -> None:
    target = _open(window, NOTE)
    QTest.keyClick(target, Qt.Key.Key_X)
    hint = _hint(window)
    assert hint.height() > 0
    assert hint.radius() == pill_radius(hint.height())
    assert hint.radius() * 2 == hint.height()
