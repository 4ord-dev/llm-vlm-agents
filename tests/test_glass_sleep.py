"""The glass dims before a minimise and brightens after the restore (fakes only)."""

from __future__ import annotations

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from agent_project.consts import GLASS_WAKE_DELAY_SM_MS
from agent_project.gui.glass_sleep import NATIVE_BECOME_KEY, GlassSleep

WAKE_WAIT_MS = GLASS_WAKE_DELAY_SM_MS + 60
LEVEL_STEP = 0.05
LEVEL_STEPS = 20
WATCHDOG_MS = 30


def _sleep(qapp, still_motion):
    window = QWidget()
    levels: list[float] = []
    minimized: list[int] = []
    sleep = GlassSleep(
        window,
        set_level=levels.append,
        miniaturize=lambda: minimized.append(len(levels)),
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
    QTest.qWait(WATCHDOG_MS * 3)
    assert levels[-1] == 0.0
    window.deleteLater()


def test_the_picture_never_gets_brighter_while_it_dims() -> None:
    from agent_project.gui.glass_sleep import sleep_mix

    glass_luminance, base_luminance = 1.0, 0.2
    proxies = []
    for step in range(LEVEL_STEPS + 1):
        base, glass_factor = sleep_mix(step * LEVEL_STEP)
        proxies.append(
            base * base_luminance + glass_factor * glass_luminance * (1 - base)
        )
    assert proxies == sorted(proxies, reverse=True)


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


def test_it_listens_for_the_two_notifications(qapp, still_motion) -> None:
    class Center:
        def __init__(self) -> None:
            self.names: list[str] = []

        def addObserverForName_object_queue_usingBlock_(  # noqa: N802
            self, name, source, queue, handler
        ):
            self.names.append(name)
            return name

    window, sleep, _levels, _minimized = _sleep(qapp, still_motion)
    center = Center()
    sleep.observe(center, object())
    assert set(center.names) == {
        "NSWindowDidDeminiaturizeNotification",
        NATIVE_BECOME_KEY,
    }
    window.deleteLater()
