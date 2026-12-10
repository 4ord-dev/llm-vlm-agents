"""The glass dims before a minimise and brightens after the restore (fakes only)."""

from __future__ import annotations

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from agent_project.consts import GLASS_WAKE_DELAY_MS
from agent_project.gui.glass_sleep import NATIVE_BECOME_KEY, GlassSleep

WAKE_WAIT_MS = GLASS_WAKE_DELAY_MS + 60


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


def test_a_deminiaturize_wakes_the_glass_after_the_delay(qapp, still_motion) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_deminiaturize()
    assert levels[-1] == 1.0
    QTest.qWait(WAKE_WAIT_MS)
    assert levels[-1] == 0.0
    window.deleteLater()


def test_become_key_without_our_minimize_does_nothing(qapp, still_motion) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.on_become_key()
    QTest.qWait(WAKE_WAIT_MS)
    assert levels == []
    window.deleteLater()


def test_become_key_after_our_minimize_wakes_the_glass(qapp, still_motion) -> None:
    window, sleep, levels, _minimized = _sleep(qapp, still_motion)
    sleep.request_minimize()
    sleep.on_become_key()
    sleep.on_become_key()
    QTest.qWait(WAKE_WAIT_MS)
    assert levels[-1] == 0.0
    assert levels.count(0.0) == 1
    window.deleteLater()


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
