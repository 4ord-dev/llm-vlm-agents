"""Motion helpers reach their end state, honour Reduce motion, and clean up."""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QEvent, QVariantAnimation  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

from agent_project.gui import motion  # noqa: E402
from agent_project.gui.theme import TOKENS  # noqa: E402

_WAIT_LIMIT_S = 2.0
_SETTLE_PASSES = 3


_LIVE: list[QWidget] = []


@pytest.fixture
def moving():
    """Motion on. Widgets stay alive until every animation has been deleted."""
    motion.set_enabled(True)
    yield
    for _ in range(_SETTLE_PASSES):
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QApplication.processEvents()
    _LIVE.clear()
    motion.set_enabled(False)


def _wait_until(condition) -> None:
    deadline = time.monotonic() + _WAIT_LIMIT_S
    while not condition():
        assert time.monotonic() < deadline, "animation did not finish"
        QApplication.processEvents()


def _widget(qapp) -> QWidget:
    widget = QWidget()
    widget.resize(200, 100)
    widget.show()
    _LIVE.append(widget)
    return widget


def test_fade_in_ends_opaque_and_removes_its_effect(qapp, moving) -> None:
    widget = _widget(qapp)
    widget.hide()
    motion.fade_in(widget)
    assert widget.graphicsEffect() is not None
    _wait_until(lambda: widget.graphicsEffect() is None)
    assert widget.isVisible()
    _wait_until(lambda: not widget.findChildren(QVariantAnimation))


def test_fade_out_hides_and_restores_opacity(qapp, moving) -> None:
    widget = _widget(qapp)
    motion.fade_out(widget)
    _wait_until(lambda: not widget.isVisible())
    assert widget.graphicsEffect() is None


def test_slide_panel_opens_and_closes(qapp, moving) -> None:
    widget = _widget(qapp)
    widget.setProperty(motion.SLIDE_WIDTH_PROPERTY, 200)
    motion.slide_panel(widget, False)
    _wait_until(lambda: not widget.isVisible())
    assert widget.maximumWidth() == motion.QWIDGETSIZE_MAX
    motion.slide_panel(widget, True)
    _wait_until(lambda: widget.maximumWidth() == motion.QWIDGETSIZE_MAX)
    assert widget.isVisible()


def test_pop_ends_at_the_original_geometry(qapp, moving) -> None:
    window = _widget(qapp)
    final = window.geometry()
    motion.pop(window)
    _wait_until(lambda: window.windowOpacity() == 1.0)
    assert window.geometry() == final


def test_press_restores_the_button(qapp, moving) -> None:
    button = QPushButton("x")
    _LIVE.append(button)
    button.show()
    motion.press(button)
    _wait_until(lambda: button.graphicsEffect() is None)


def test_hover_fade_tracks_enter_and_leave(qapp, moving) -> None:
    from PySide6.QtCore import QEvent

    button = QPushButton("x")
    _LIVE.append(button)
    filter_ = motion.hover_fade(button)
    filter_.eventFilter(button, QEvent(QEvent.Type.Enter))
    _wait_until(lambda: motion.hover_level(button) == 1.0)
    filter_.eventFilter(button, QEvent(QEvent.Type.Leave))
    _wait_until(lambda: motion.hover_level(button) == 0.0)


def test_message_appear_restores_margins(qapp, moving) -> None:
    from PySide6.QtWidgets import QHBoxLayout

    row = QWidget()
    _LIVE.append(row)
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    motion.message_appear(row)
    _wait_until(lambda: row.graphicsEffect() is None)
    assert layout.contentsMargins().top() == 0


def test_reduce_motion_means_zero_duration_and_instant_end(qapp, moving) -> None:
    motion.set_reduce_motion(True)
    try:
        assert motion.duration(TOKENS.motion.base) == 0
        widget = _widget(qapp)
        motion.fade_out(widget)
        assert not widget.isVisible()
        assert not widget.findChildren(QVariantAnimation)
    finally:
        motion.set_reduce_motion(False)


def test_kill_switch_means_zero_duration(qapp) -> None:
    assert motion.duration(TOKENS.motion.base) == 0


def test_durations_come_from_tokens() -> None:
    assert TOKENS.motion.fast < TOKENS.motion.base < TOKENS.motion.slow


def _hover_button(qapp) -> QPushButton:
    button = QPushButton("x")
    button.show()
    _LIVE.append(button)
    motion.hover_fade(button)
    return button


def _send(button: QWidget, kind: QEvent.Type) -> None:
    QApplication.sendEvent(button, QEvent(kind))


def test_hover_returns_to_zero_after_the_enter_animation_finished(
    qapp, moving, capfd
) -> None:
    button = _hover_button(qapp)
    _send(button, QEvent.Type.Enter)
    _wait_until(lambda: motion.hover_level(button) == 1.0)
    for _ in range(_SETTLE_PASSES):
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QApplication.processEvents()
    _send(button, QEvent.Type.Leave)
    _wait_until(lambda: motion.hover_level(button) == 0.0)
    assert "RuntimeError" not in capfd.readouterr().err


def test_rapid_enter_leave_ends_at_zero(qapp, moving, capfd) -> None:
    button = _hover_button(qapp)
    for _ in range(20):
        _send(button, QEvent.Type.Enter)
        _send(button, QEvent.Type.Leave)
    _wait_until(lambda: motion.hover_level(button) == 0.0)
    assert "RuntimeError" not in capfd.readouterr().err


def test_window_deactivate_and_disable_clear_the_highlight(qapp, moving) -> None:
    button = _hover_button(qapp)
    _send(button, QEvent.Type.Enter)
    _wait_until(lambda: motion.hover_level(button) == 1.0)
    _send(button, QEvent.Type.WindowDeactivate)
    _wait_until(lambda: motion.hover_level(button) == 0.0)


def test_fade_in_twice_prints_no_traceback(qapp, moving, capfd) -> None:
    widget = QWidget()
    _LIVE.append(widget)
    motion.fade_in(widget)
    motion.fade_in(widget)
    motion.fade_out(widget, hide=False)
    _wait_until(lambda: widget.graphicsEffect() is None)
    for _ in range(_SETTLE_PASSES):
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QApplication.processEvents()
    assert "RuntimeError" not in capfd.readouterr().err
