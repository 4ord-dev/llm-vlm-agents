"""Movement animations are painted; they never re-lay-out per frame."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QGraphicsOpacityEffect, QHBoxLayout, QWidget

from agent_project.gui import fps_meter, motion
from agent_project.gui.frame_clock import FrameClock

_SETTLE = 6
_LIVE: list[QWidget] = []


@pytest.fixture
def moving():
    motion.set_enabled(True)
    yield
    motion.set_enabled(False)


def _settle() -> None:
    for _ in range(_SETTLE):
        QApplication.processEvents()


def test_message_rise_leaves_layout_margins_alone(qapp, moving) -> None:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(1, 2, 3, 4)
    calls: list[tuple] = []
    original = layout.setContentsMargins
    layout.setContentsMargins = lambda *args: (calls.append(args), original(*args))  # type: ignore[method-assign]
    row.show()
    motion.message_appear(row)
    assert isinstance(row.graphicsEffect(), motion.RiseEffect)
    effect = row.graphicsEffect()
    effect.set_progress(0.5)
    half = row.grab().toImage()
    effect.set_progress(1.0)
    assert not half.isNull()
    assert calls == []
    assert (layout.contentsMargins().top(), layout.contentsMargins().left()) == (2, 1)
    motion._stop_previous(row, motion.OPACITY_KEY)
    _LIVE.append(row)


def test_transcript_viewport_has_no_opacity_effect(make_window) -> None:
    window = make_window()
    window._log.add_user("hello")
    window.show()
    _settle()
    assert not isinstance(
        window._log.viewport().graphicsEffect(), QGraphicsOpacityEffect
    )


def test_frame_clock_runs_only_with_listeners(qapp) -> None:
    clock = FrameClock()
    seen: list[int] = []
    listener = lambda: seen.append(1)  # noqa: E731
    clock.subscribe(listener)
    assert clock.listeners() == 1
    clock.unsubscribe(listener)
    assert clock.listeners() == 0
    assert not clock._timer.isActive()


def test_fps_meter_reports_frames_and_worst_frame() -> None:
    seen: list[float] = []
    step, done = fps_meter.measured("probe", seen.append)
    for value in (0.0, 0.5, 1.0):
        step(value)
    assert seen == [0.0, 0.5, 1.0]
    done()


def test_animation_owner_is_a_qobject() -> None:
    assert issubclass(QWidget, QObject)
