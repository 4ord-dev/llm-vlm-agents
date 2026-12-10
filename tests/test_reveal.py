"""First-frame reveal and the black-flash bisect switches (headless parts)."""

from __future__ import annotations

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from agent_project.consts import (
    GUI_NO_BACKDROP_ENV,
    GUI_NO_PREWARM_ENV,
    GUI_NO_REVEAL_ENV,
    GUI_NO_VEIL_ENV,
    GUI_REVEAL_FADE_MS,
    GUI_REVEAL_FRAMES,
    VOICE_PREWARM_DELAY_MS,
)
from agent_project.gui import app as gui_app
from agent_project.gui import backdrop, paint_debug
from agent_project.gui.frame_clock import frame_clock
from agent_project.gui.reveal import FirstFrameReveal
from agent_project.gui.theme import TOKENS

WAIT_STEP_MS = 20
WAIT_STEPS = 80
MAX_VEIL_ALPHA = 28


def _wait(until) -> None:
    for _ in range(WAIT_STEPS):
        if until():
            return
        QTest.qWait(WAIT_STEP_MS)


def _opacities(widget: QWidget, reveal: FirstFrameReveal) -> list[float]:
    seen: list[float] = []
    reveal.on_show()
    seen.append(widget.windowOpacity())
    reveal.on_painted()
    for _ in range(WAIT_STEPS):
        QTest.qWait(WAIT_STEP_MS)
        seen.append(widget.windowOpacity())
        if seen[-1] >= 1.0:
            break
    return seen


def test_opacity_is_zero_until_painted_then_rises_monotonically(
    qapp, still_motion
) -> None:
    import agent_project.gui.motion as motion

    motion.set_enabled(True)
    widget = QWidget()
    widget.show()
    reveal = FirstFrameReveal(widget, armed=True)
    try:
        seen = _opacities(widget, reveal)
    finally:
        motion.set_enabled(False)
    assert seen[0] == 0.0 and seen[-1] == 1.0
    assert seen == sorted(seen)
    widget.close()


def test_an_unarmed_reveal_never_touches_the_opacity(qapp) -> None:
    widget = QWidget()
    reveal = FirstFrameReveal(widget, armed=False)
    reveal.on_show()
    reveal.on_painted()
    assert widget.windowOpacity() == 1.0


def test_the_reveal_waits_the_configured_frames_and_leaves_the_clock(qapp) -> None:
    widget = QWidget()
    widget.show()
    reveal = FirstFrameReveal(widget, armed=True)
    reveal.on_show()
    before = frame_clock().listeners()
    reveal.on_painted()
    assert frame_clock().listeners() == before + 1
    _wait(lambda: frame_clock().listeners() == before)
    assert frame_clock().listeners() == before
    assert GUI_REVEAL_FRAMES >= 1 and GUI_REVEAL_FADE_MS > 0
    widget.close()


def test_the_veil_is_never_darker_than_the_background_bottom() -> None:
    assert TOKENS.glass.glass_base_alpha <= MAX_VEIL_ALPHA
    veil = TOKENS.glass_tint[:3]
    assert sum(veil) >= sum(TOKENS.bg_bottom[:3])


def test_no_blur_is_built_before_the_first_paint(make_window) -> None:
    window = make_window()
    before = backdrop.builds()
    window._backdrop.invalidate()
    QApplication.processEvents()
    assert backdrop.builds() == before or window._painted_since_show
    window.show()
    for _ in range(6):
        QApplication.processEvents()
    assert window._painted_since_show


def test_the_bisect_switches_read_the_environment(monkeypatch) -> None:
    for name, check in (
        (GUI_NO_BACKDROP_ENV, paint_debug.no_backdrop),
        (GUI_NO_VEIL_ENV, paint_debug.no_veil),
    ):
        monkeypatch.delenv(name, raising=False)
        assert not check()
        monkeypatch.setenv(name, "1")
        assert check()


def test_no_reveal_keeps_the_window_opaque_through_show_and_paint(
    qapp, monkeypatch
) -> None:
    monkeypatch.setenv(GUI_NO_REVEAL_ENV, "1")
    widget = QWidget()
    reveal = FirstFrameReveal(widget, armed=True)
    seen = [widget.windowOpacity()]
    widget.show()
    reveal.on_show()
    seen.append(widget.windowOpacity())
    reveal.on_painted()
    for _ in range(6):
        QTest.qWait(WAIT_STEP_MS)
        seen.append(widget.windowOpacity())
    assert set(seen) == {1.0}
    widget.close()


def test_no_prewarm_schedules_no_timer(make_window, monkeypatch) -> None:
    window = make_window()
    scheduled: list[int] = []
    monkeypatch.setattr(
        gui_app.QTimer, "singleShot", lambda *args: scheduled.append(args[0])
    )
    monkeypatch.setenv(GUI_NO_PREWARM_ENV, "1")
    assert gui_app.schedule_prewarm(window) is False
    assert scheduled == []
    monkeypatch.delenv(GUI_NO_PREWARM_ENV)
    assert gui_app.schedule_prewarm(window) is True
    assert scheduled == [VOICE_PREWARM_DELAY_MS]


def test_the_native_timeline_is_a_no_op_off_macos_or_without_the_switch(
    monkeypatch, qapp
) -> None:
    from PySide6.QtWidgets import QWidget

    from agent_project.consts import GUI_DEBUG_PAINT_ENV
    from agent_project.gui import paint_debug

    scheduled: list[object] = []
    monkeypatch.setattr(
        paint_debug.QTimer, "singleShot", lambda *args: scheduled.append(args)
    )
    window = QWidget()
    monkeypatch.delenv(GUI_DEBUG_PAINT_ENV, raising=False)
    paint_debug.log_native_timeline(window)
    monkeypatch.setenv(GUI_DEBUG_PAINT_ENV, "1")
    paint_debug.log_native_timeline(window)
    assert scheduled == []
    window.deleteLater()


def test_vibrancy_views_are_forced_active_so_a_background_window_keeps_its_glass() -> (
    None
):
    from agent_project.gui.glass import NS_VISUAL_EFFECT_ACTIVE, keep_effects_active

    class FakeEffectView:
        def __init__(self) -> None:
            self.states: list[int] = []

        def subviews(self) -> list:
            return []

        def setState_(self, state: int) -> None:  # noqa: N802 - Cocoa naming
            self.states.append(state)

    FakeEffectView.__name__ = "NSVisualEffectView"

    class Root:
        def __init__(self, children: list) -> None:
            self.children = children

        def subviews(self) -> list:
            return self.children

    views = [FakeEffectView(), FakeEffectView()]
    assert keep_effects_active(Root(views)) == len(views)
    assert all(view.states == [NS_VISUAL_EFFECT_ACTIVE] for view in views)


KEY_WAIT_MS = 250


def _armed(widget, key_of) -> FirstFrameReveal:
    return FirstFrameReveal(widget, armed=True, key_of=key_of)


def test_the_reveal_waits_for_the_key_window_then_fades(qapp, still_motion) -> None:
    widget = QWidget()
    widget.show()
    key = {"on": False}
    reveal = _armed(widget, lambda: key["on"])
    reveal.on_show()
    reveal.on_painted()
    QTest.qWait(KEY_WAIT_MS)
    assert widget.windowOpacity() == 0.0
    key["on"] = True
    _wait(lambda: widget.windowOpacity() == 1.0)
    assert widget.windowOpacity() == 1.0
    widget.close()


def test_the_reveal_gives_up_waiting_for_the_key_after_the_timeout(
    qapp, still_motion, monkeypatch
) -> None:
    from agent_project.gui import reveal as reveal_module

    monkeypatch.setattr(reveal_module, "GUI_REVEAL_KEY_TIMEOUT_MS", 0)
    widget = QWidget()
    widget.show()
    reveal = _armed(widget, lambda: False)
    reveal.on_show()
    reveal.on_painted()
    _wait(lambda: widget.windowOpacity() == 1.0)
    assert widget.windowOpacity() == 1.0
    widget.close()


def test_a_restore_hides_the_window_again_until_it_is_key(qapp, still_motion) -> None:
    widget = QWidget()
    widget.show()
    key = {"on": True}
    reveal = _armed(widget, lambda: key["on"])
    reveal.on_show()
    reveal.on_painted()
    _wait(lambda: widget.windowOpacity() == 1.0)
    key["on"] = False
    reveal.on_restore()
    assert widget.windowOpacity() == 0.0
    key["on"] = True
    _wait(lambda: widget.windowOpacity() == 1.0)
    assert widget.windowOpacity() == 1.0
    widget.close()


def _restore_event():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QWindowStateChangeEvent

    return QWindowStateChangeEvent(Qt.WindowState.WindowMinimized)


def _hook_calls(make_window, monkeypatch) -> list[str]:
    window = make_window()
    calls: list[str] = []
    monkeypatch.setattr(window._glass, "make_key", lambda _w: calls.append("key"))
    monkeypatch.setattr(window._reveal, "on_restore", lambda: calls.append("restore"))
    window.changeEvent(_restore_event())
    return calls


def test_a_restore_runs_the_hooks(make_window, monkeypatch) -> None:
    from agent_project.consts import GUI_NO_RESTORE_HOOKS_ENV

    monkeypatch.delenv(GUI_NO_RESTORE_HOOKS_ENV, raising=False)
    assert _hook_calls(make_window, monkeypatch) == ["key", "restore"]


def test_the_bisect_switch_skips_the_restore_hooks(make_window, monkeypatch) -> None:
    from agent_project.consts import GUI_NO_RESTORE_HOOKS_ENV

    monkeypatch.setenv(GUI_NO_RESTORE_HOOKS_ENV, "1")
    assert _hook_calls(make_window, monkeypatch) == []
