"""The whole composer block hovers, focuses and takes a click, not just the input."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

HALF = 2


def _ready(make_window):
    window = make_window()
    window.resize(1180, 800)
    window.show()
    QApplication.processEvents()
    return window


def _click(widget, point: QPoint) -> None:
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        event = QMouseEvent(
            kind,
            point,
            widget.mapToGlobal(point),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(widget, event)
    QApplication.processEvents()


def test_the_input_has_no_frame_or_hover_of_its_own(make_window) -> None:
    window = _ready(make_window)
    prompt = window._prompt
    assert not prompt.testAttribute(Qt.WidgetAttribute.WA_Hover)
    assert not prompt.testAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect)


def test_a_click_on_the_margin_focuses_the_input_with_the_caret_at_the_end(
    make_window,
) -> None:
    window = _ready(make_window)
    panel, prompt = window._composer, window._prompt
    prompt.setPlainText("hello there")
    prompt.moveCursor(prompt.textCursor().MoveOperation.Start)
    window.setFocus()
    QApplication.processEvents()
    assert not prompt.hasFocus()
    _click(panel, QPoint(panel.glass_rect().toRect().left() + HALF, HALF * 4))
    assert prompt.hasFocus()
    assert prompt.textCursor().position() == len("hello there")


def test_a_click_on_the_chips_strip_focuses_the_input(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    window.setFocus()
    chips = panel.chips
    chips.show()
    _click(chips, QPoint(HALF, HALF))
    assert panel.prompt.hasFocus()


def test_a_click_in_the_gap_between_rows_focuses_the_input(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    window.setFocus()
    gap = QPoint(panel.width() // 2, panel.chips.geometry().bottom() + 1)
    _click(panel, gap)
    assert panel.prompt.hasFocus()


def test_the_ring_follows_the_whole_block(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    panel.prompt.clearFocus()
    QApplication.processEvents()
    quiet = panel.grab().toImage()
    panel.prompt.setFocus()
    QApplication.processEvents()
    assert panel.focus_ring_level() == 1.0
    ringed = panel.grab().toImage()
    edge = panel.glass_rect().toRect()
    probe = (edge.center().x(), edge.top())
    assert ringed.pixelColor(*probe) != quiet.pixelColor(*probe)


def test_clicking_the_mic_does_not_take_focus_from_the_input(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    panel.prompt.setFocus()
    QApplication.processEvents()
    assert panel.mic.focusPolicy() == Qt.FocusPolicy.TabFocus
    assert panel.plus.focusPolicy() == Qt.FocusPolicy.TabFocus
    assert panel.send_button.focusPolicy() == Qt.FocusPolicy.TabFocus
    assert panel.prompt.hasFocus()


FOCUS_WAIT_MS = 260
BUILD_WAIT_MS = 120
LUMINANCE_SLOP = 2
SAMPLE_STEP = 6


def _glass_luminance(window) -> float:
    image = window._composer.grab().toImage()
    glass = window._composer.glass_rect().toRect().adjusted(60, 10, -60, -10)
    values = [
        image.pixelColor(x, y).lightness()
        for x in range(glass.left(), glass.right(), SAMPLE_STEP)
        for y in range(glass.top(), glass.bottom(), SAMPLE_STEP)
    ]
    return sum(values) / len(values)


def _focus(window, kind: QEvent.Type) -> None:
    from PySide6.QtGui import QFocusEvent

    QApplication.sendEvent(window._prompt, QFocusEvent(kind))


def test_focus_darkens_the_glass_and_focus_out_restores_it(make_window) -> None:
    from PySide6.QtTest import QTest

    from agent_project.gui import motion

    motion.set_enabled(True)
    window = _ready(make_window)
    QTest.qWait(BUILD_WAIT_MS)
    before = _glass_luminance(window)
    _focus(window, QEvent.Type.FocusIn)
    QTest.qWait(FOCUS_WAIT_MS)
    assert window._composer.focus_ring_level() == 1.0
    assert _glass_luminance(window) < before
    _focus(window, QEvent.Type.FocusOut)
    QTest.qWait(FOCUS_WAIT_MS)
    assert abs(_glass_luminance(window) - before) <= LUMINANCE_SLOP


def test_the_strong_blur_is_built_only_while_focused(make_window) -> None:
    from PySide6.QtTest import QTest

    from agent_project.gui import backdrop

    window = _ready(make_window)
    QTest.qWait(BUILD_WAIT_MS)
    before = backdrop.strong_builds()
    window._backdrop.invalidate()
    QTest.qWait(BUILD_WAIT_MS)
    assert backdrop.strong_builds() == before
    _focus(window, QEvent.Type.FocusIn)
    QTest.qWait(BUILD_WAIT_MS)
    focused = backdrop.strong_builds()
    assert focused > before
    window._backdrop.invalidate()
    QTest.qWait(BUILD_WAIT_MS)
    assert backdrop.strong_builds() == focused + 1


def test_a_still_motion_jumps_straight_to_focused(make_window) -> None:
    window = _ready(make_window)
    _focus(window, QEvent.Type.FocusIn)
    assert window._composer.focus_ring_level() == 1.0
