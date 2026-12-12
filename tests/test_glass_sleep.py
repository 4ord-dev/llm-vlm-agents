"""The glass dims before a minimise and brightens after the restore (fakes only)."""

from __future__ import annotations

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    GLASS_PARK_PROBE_MS,
    GLASS_WAKE_DELAY_SM_MS,
)
from agent_project.gui.glass_sleep import (
    NATIVE_BECOME_KEY,
    NATIVE_RESIGN_ACTIVE,
    GlassSleep,
)

WAKE_WAIT_MS = GLASS_WAKE_DELAY_SM_MS + 300
LEVEL_STEP = 0.05
LEVEL_STEPS = 20
WATCHDOG_MS = 30


def _sleep(qapp, still_motion, stage_manager: bool = True, state=None):
    window = QWidget()
    state = state if state is not None else {"key": True, "occluded": False}
    levels: list[float] = []
    minimized: list[int] = []
    sleep = GlassSleep(
        window,
        set_level=levels.append,
        miniaturize=lambda: minimized.append(len(levels)),
        stage_manager=lambda: stage_manager,
        is_key=lambda: state["key"],
        is_occluded=lambda: state["occluded"],
    )
    return window, sleep, levels, minimized


def test_minimize_dims_the_glass_and_then_minimizes(qapp, still_motion) -> None:
    window, sleep, levels, minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    assert levels[-1] == 1.0
    assert minimized == [len(levels)]
    window.deleteLater()


def test_a_dock_restore_wakes_the_glass_at_once(qapp, still_motion) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_deminiaturize()
    assert levels[-1] == 0.0
    window.deleteLater()


def test_become_key_without_our_minimize_does_nothing(qapp, still_motion) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.on_become_key()
    QTest.qWait(WAKE_WAIT_MS)
    assert levels == []
    window.deleteLater()


def test_a_stage_manager_restore_waits_out_the_grey_frame(qapp, still_motion) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_become_key()
    sleep.on_become_key()
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS // 2)
    assert levels[-1] == 1.0
    QTest.qWait(WAKE_WAIT_MS)
    assert levels[-1] == 0.0
    assert levels.count(0.0) == 1
    window.deleteLater()


def test_sleep_and_wake_use_a_soft_sine_curve(qapp, still_motion, monkeypatch) -> None:
    from PySide6.QtCore import QEasingCurve

    from agent_project.gui import glass_sleep

    easings: list[object] = []
    original = glass_sleep.animate

    def spy(*args, **kwargs):
        easings.append(kwargs.get("easing"))
        return original(*args, **kwargs)

    monkeypatch.setattr(glass_sleep, "animate", spy)
    window, sleep, _levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_deminiaturize()
    assert easings == [QEasingCurve.Type.InOutSine] * 2
    window.deleteLater()


def test_the_watchdog_wakes_a_glass_that_never_gets_its_key(
    qapp, still_motion, monkeypatch
) -> None:
    from agent_project.gui import glass_sleep

    monkeypatch.setattr(glass_sleep, "GLASS_SLEEP_MAX_MS", WATCHDOG_MS)
    monkeypatch.setattr(glass_sleep, "GLASS_WAKE_DELAY_SM_MS", WAKE_WAIT_MS * 10)
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_become_key()
    QTest.qWait(WATCHDOG_MS * 10)
    assert levels[-1] == 0.0
    window.deleteLater()


def test_the_glass_is_never_lowered_while_the_overlay_is_not_solid(
    make_window, monkeypatch
) -> None:
    window = make_window()
    glass_alphas: list[float] = []
    monkeypatch.setattr(
        window._glass, "set_alpha", lambda _w, alpha: glass_alphas.append(alpha)
    )
    overlays: list[float] = []
    original = window.set_sleep_level
    monkeypatch.setattr(
        window, "set_sleep_level", lambda v: (overlays.append(v), original(v))
    )
    for step in range(LEVEL_STEPS + 1):
        window.set_sleep_level(step * LEVEL_STEP)
    for step in range(LEVEL_STEPS, -1, -1):
        window.set_sleep_level(step * LEVEL_STEP)
    assert glass_alphas == []
    assert overlays[LEVEL_STEPS] == 1.0 and overlays[-1] == 0.0


def test_the_overlay_sits_behind_the_content_and_hides_at_zero(make_window) -> None:
    window = make_window()
    window.resize(400, 300)
    window.show()
    window.set_sleep_level(1.0)
    overlay = window._sleep_overlay
    assert overlay.isVisible() and overlay.geometry() == window.rect()
    children = window.children()
    assert children.index(overlay) < children.index(window._rail)
    window.set_sleep_level(0.0)
    assert not overlay.isVisible()


def test_a_sleeping_glass_wakes_on_any_key_even_without_the_flag(
    qapp, still_motion
) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_deminiaturize()
    QTest.qWait(WAKE_WAIT_MS)
    sleep._apply(1.0)
    sleep.on_become_key()
    assert levels[-1] == 0.0
    window.deleteLater()


def test_it_listens_for_the_window_and_app_notifications(qapp, still_motion) -> None:
    class Center:
        def __init__(self) -> None:
            self.names: list[str] = []
            self.sources: dict[str, object] = {}

        def addObserverForName_object_queue_usingBlock_(  # noqa: N802
            self, name, source, queue, handler
        ):
            self.names.append(name)
            self.sources[name] = source
            return name

    window, sleep, _levels, _minimized = _sleep(qapp, still_motion)
    center = Center()
    native = object()
    tokens = sleep.observe(center, native)
    assert set(center.names) == {
        "NSWindowDidDeminiaturizeNotification",
        NATIVE_BECOME_KEY,
        "NSWindowDidResignKeyNotification",
        "NSWindowDidChangeOcclusionStateNotification",
        NATIVE_RESIGN_ACTIVE,
    }
    assert center.sources[NATIVE_RESIGN_ACTIVE] is None
    assert center.sources[NATIVE_BECOME_KEY] is native
    assert len(tokens) == len(center.names)
    window.deleteLater()


def test_become_key_before_deminiaturize_still_wakes_at_once_without_stage_manager(
    qapp, still_motion
) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion, stage_manager=False)
    sleep.request_minimize()
    sleep.on_become_key()
    sleep.on_deminiaturize()
    assert levels[-1] == 0.0
    window.deleteLater()


def test_stage_manager_on_waits_for_become_key_alone(qapp, still_motion) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_become_key()
    assert levels[-1] == 1.0
    QTest.qWait(WAKE_WAIT_MS)
    assert levels[-1] == 0.0
    window.deleteLater()


def test_deminiaturize_cancels_a_pending_stage_manager_wait(qapp, still_motion) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_become_key()
    assert levels[-1] == 1.0
    sleep.on_deminiaturize()
    assert levels[-1] == 0.0
    window.deleteLater()


def _parked_state() -> dict[str, bool]:
    return {"key": False, "occluded": True}


def test_parking_greys_the_window_without_minimising_and_wakes_after_550(
    qapp, still_motion
) -> None:
    window, sleep, levels, minimized = _sleep(qapp, still_motion, state=_parked_state())
    sleep.on_resign_key()
    assert levels[-1] == 1.0
    assert minimized == []
    sleep.on_become_key()
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS // 2)
    assert levels[-1] == 1.0
    QTest.qWait(WAKE_WAIT_MS)
    assert levels[-1] == 0.0
    assert levels.count(0.0) == 1
    window.deleteLater()


def test_resigning_key_without_stage_manager_changes_nothing(
    qapp, still_motion
) -> None:
    window, sleep, levels, _minimized = _sleep(
        qapp, still_motion, stage_manager=False, state=_parked_state()
    )
    sleep.on_resign_key()
    assert levels == []
    window.deleteLater()


def test_resigning_key_while_still_visible_changes_nothing(qapp, still_motion) -> None:
    state = {"key": False, "occluded": False}
    window, sleep, levels, _minimized = _sleep(qapp, still_motion, state=state)
    sleep.on_resign_key()
    sleep.on_occlusion_changed()
    assert levels == []
    window.deleteLater()


def test_become_key_before_occlusion_stays_clear(qapp, still_motion) -> None:
    state = {"key": False, "occluded": False}
    window, sleep, levels, _minimized = _sleep(qapp, still_motion, state=state)
    sleep.on_resign_key()
    state["key"] = True
    sleep.on_become_key()
    state["occluded"] = True
    sleep.on_occlusion_changed()
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS * 2)
    assert levels == []
    assert sleep.level == 0.0
    window.deleteLater()


def test_occlusion_between_resign_and_return_greys_at_once(qapp, still_motion) -> None:
    from agent_project.gui import glass_sleep

    state = {"key": False, "occluded": False}
    window, sleep, levels, _minimized = _sleep(qapp, still_motion, state=state)
    calls: list[float] = []
    original = glass_sleep.animate

    def spy(owner, start, end, *args, **kwargs):
        calls.append(start)
        return original(owner, start, end, *args, **kwargs)

    glass_sleep.animate = spy
    try:
        sleep.on_resign_key()
        sleep.on_occlusion_changed()
        assert sleep.level == 0.0
        state["key"] = True
        sleep.on_become_key()
        assert sleep.level == 1.0
        assert calls == []
        QTest.qWait(GLASS_WAKE_DELAY_SM_MS * 2)
        assert levels[-1] == 0.0
    finally:
        glass_sleep.animate = original
    window.deleteLater()


def test_resign_and_return_without_occlusion_does_nothing(qapp, still_motion) -> None:
    state = {"key": False, "occluded": False}
    window, sleep, levels, _minimized = _sleep(qapp, still_motion, state=state)
    sleep.on_resign_key()
    state["key"] = True
    sleep.on_become_key()
    QTest.qWait(GLASS_PARK_PROBE_MS * 2)
    assert levels == []
    window.deleteLater()


def test_a_second_park_inside_the_wake_wait_drops_the_stale_wake(
    qapp, still_motion
) -> None:
    state = _parked_state()
    window, sleep, levels, _minimized = _sleep(qapp, still_motion, state=state)
    sleep.on_resign_key()
    assert levels[-1] == 1.0
    state["key"] = True
    sleep.on_become_key()
    state["key"] = False
    state["occluded"] = True
    sleep.on_resign_key()
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS * 2)
    assert levels.count(0.0) == 0
    state["key"] = True
    sleep.on_become_key()
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS * 2)
    assert levels.count(0.0) == 1
    window.deleteLater()


def test_parking_during_the_wake_starts_from_the_current_level(
    qapp, still_motion, monkeypatch
) -> None:
    from agent_project.gui import glass_sleep

    state = _parked_state()
    window, sleep, _levels, _minimized = _sleep(qapp, still_motion, state=state)
    sleep._level = 0.4
    sleep._waking = True
    sleep._parked_by_sm = True
    starts: list[float] = []
    original = glass_sleep.animate

    def spy(owner, start, end, *args, **kwargs):
        starts.append(start)
        return original(owner, start, end, *args, **kwargs)

    monkeypatch.setattr(glass_sleep, "animate", spy)
    sleep.on_occlusion_changed()
    assert starts[0] == 0.4
    assert sleep.level == 1.0
    window.deleteLater()


def test_a_stale_generation_callback_does_not_minimise(qapp, still_motion) -> None:
    window, sleep, levels, minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep._slept(sleep._gen - 1)
    assert minimized == [len(levels)]
    sleep._wake_gen = sleep._gen - 1
    sleep._wake_from_timer()
    assert sleep.level == 1.0
    window.deleteLater()


def test_the_probe_parks_once_occlusion_catches_up(qapp, still_motion) -> None:
    state = {"key": False, "occluded": False}
    window, sleep, levels, minimized = _sleep(qapp, still_motion, state=state)
    sleep.on_resign_key()
    assert levels == []
    state["occluded"] = True
    QTest.qWait(GLASS_PARK_PROBE_MS * 2)
    assert levels[-1] == 1.0
    assert minimized == []
    window.deleteLater()


def test_occlusion_turning_visible_wakes_only_while_the_window_is_key(
    qapp, still_motion
) -> None:
    state = _parked_state()
    window, sleep, levels, _minimized = _sleep(qapp, still_motion, state=state)
    sleep.on_occlusion_changed()
    assert levels[-1] == 1.0
    state["occluded"] = False
    sleep.on_occlusion_changed()
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS * 2)
    assert levels[-1] == 1.0
    assert levels.count(0.0) == 0
    state["key"] = True
    sleep.on_occlusion_changed()
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS // 2)
    assert levels[-1] == 1.0
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS * 2)
    assert levels[-1] == 0.0
    assert levels.count(0.0) == 1
    window.deleteLater()


def test_resign_active_with_stage_manager_greys_without_occlusion(
    qapp, still_motion
) -> None:
    state = {"key": False, "occluded": False}
    window, sleep, levels, minimized = _sleep(qapp, still_motion, state=state)
    sleep.on_resign_active()
    assert levels[-1] == 1.0
    assert minimized == []
    assert sleep._parked_by_sm is True
    assert not sleep._watchdog.isActive()
    assert not sleep._wake_timer.isActive()
    window.deleteLater()


def test_resign_active_without_stage_manager_changes_nothing(
    qapp, still_motion
) -> None:
    state = {"key": False, "occluded": False}
    window, sleep, levels, minimized = _sleep(
        qapp, still_motion, stage_manager=False, state=state
    )
    sleep.on_resign_active()
    assert levels == []
    assert minimized == []
    assert sleep._parked_by_sm is False
    window.deleteLater()


def test_app_deactivate_then_become_key_wakes_once_after_550(
    qapp, still_motion
) -> None:
    state = {"key": False, "occluded": False}
    window, sleep, levels, minimized = _sleep(qapp, still_motion, state=state)
    sleep.on_resign_key()
    assert levels == []
    sleep.on_resign_active()
    assert levels[-1] == 1.0
    assert minimized == []
    state["key"] = True
    sleep.on_become_key()
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS // 2)
    assert levels[-1] == 1.0
    QTest.qWait(GLASS_WAKE_DELAY_SM_MS * 2)
    assert levels[-1] == 0.0
    assert levels.count(0.0) == 1
    window.deleteLater()


def test_resign_active_while_minimized_by_us_is_ignored(qapp, still_motion) -> None:
    window, sleep, levels, minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    parked_levels = len(levels)
    sleep.on_resign_active()
    assert len(levels) == parked_levels
    assert minimized == [parked_levels]
    assert sleep._minimized_by_us is True
    assert sleep._parked_by_sm is False
    sleep.on_deminiaturize()
    assert levels[-1] == 0.0
    window.deleteLater()
