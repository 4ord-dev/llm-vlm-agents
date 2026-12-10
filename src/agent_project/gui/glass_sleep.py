"""The glass sleeps when the window is minimised and wakes when it comes back.

macOS shows one flat grey glass frame when it swaps its minimise snapshot for the
live window. So grey is made the intended state around minimise and restore: the
glass dims over a neutral base before the window goes away, and brightens again
a moment after it is back and key.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QObject, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    GLASS_SLEEP_MAX_MS,
    GLASS_SLEEP_MS,
    GLASS_WAKE_DELAY_MS,
    GLASS_WAKE_MS,
    NATIVE_DID_DEMINIATURIZE,
    NS_WINDOW_MINIATURIZE_BUTTON,
)
from agent_project.gui import paint_debug
from agent_project.gui.motion import animate

NATIVE_BECOME_KEY = "NSWindowDidBecomeKeyNotification"
SLEEP_KEY = "glass-sleep"
MINIMIZE_SHORTCUT = "Ctrl+M"


class GlassSleep(QObject):
    """Level 0 is today's look, level 1 is asleep (glass out, grey base in)."""

    def __init__(
        self,
        window: QWidget,
        *,
        set_level: Callable[[float], None],
        miniaturize: Callable[[], None],
    ) -> None:
        super().__init__(window)
        self._window = window
        self._set_level = set_level
        self._miniaturize = miniaturize
        self._level = 0.0
        self._minimized_by_us = False
        self._wake_pending = False
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.timeout.connect(self._wake_now)

    @property
    def level(self) -> float:
        return self._level

    def _apply(self, value: float) -> None:
        self._level = value
        self._set_level(value)

    def request_minimize(self) -> None:
        """Dim the glass, then minimise; macOS snapshots the dimmed window."""
        if self._minimized_by_us:
            return
        self._minimized_by_us = True
        paint_debug.log("glass: sleep start")
        animate(
            self,
            self._level,
            1.0,
            self._apply,
            GLASS_SLEEP_MS,
            on_done=self._slept,
            key=SLEEP_KEY,
        )

    def _slept(self) -> None:
        paint_debug.log("glass: sleep done")
        self._miniaturize()

    def on_deminiaturize(self) -> None:
        if self._minimized_by_us:
            self._schedule_wake()

    def on_become_key(self) -> None:
        """Stage Manager sends no deminiaturize: the first key then wakes."""
        if self._minimized_by_us:
            self._schedule_wake()
            return
        if self._level > 0.0:
            self._wake_now()

    def _schedule_wake(self) -> None:
        if self._wake_pending:
            return
        self._wake_pending = True
        QTimer.singleShot(GLASS_WAKE_DELAY_MS, self, self._wake_now)
        self._watchdog.start(GLASS_SLEEP_MAX_MS)

    def _wake_now(self) -> None:
        self._watchdog.stop()
        self._wake_pending = False
        self._minimized_by_us = False
        if self._level <= 0.0:
            return
        paint_debug.log("glass: wake start")
        animate(
            self,
            self._level,
            0.0,
            self._apply,
            GLASS_WAKE_MS,
            on_done=lambda: paint_debug.log("glass: wake done"),
            key=SLEEP_KEY,
            easing=QEasingCurve.Type.OutCubic,
        )

    def observe(self, center, native) -> list[object]:
        """Listen for the notifications that wake the glass."""
        handlers = {
            NATIVE_DID_DEMINIATURIZE: lambda _n: self.on_deminiaturize(),
            NATIVE_BECOME_KEY: lambda _n: self.on_become_key(),
        }
        return [
            center.addObserverForName_object_queue_usingBlock_(
                name, native, None, handler
            )
            for name, handler in handlers.items()
        ]


def install_glass_sleep(window, glass, awake_alpha: Callable[[], float]):
    """Wire the sleep to the real NSWindow; None when it cannot or must not run."""
    if paint_debug.no_glass_sleep() or not glass.window_active:
        return None
    if QGuiApplication.platformName() != "cocoa":
        return None
    try:
        objc = importlib.import_module("objc")
        foundation = importlib.import_module("Foundation")
        native = objc.objc_object(c_void_p=int(window.winId())).window()
    except Exception:  # noqa: BLE001 - the window just minimises as before
        return None

    def set_level(value: float) -> None:
        window.set_sleep_level(value)
        glass.set_alpha(window, awake_alpha() * (1.0 - value))

    sleep = GlassSleep(
        window, set_level=set_level, miniaturize=lambda: native.miniaturize_(None)
    )
    sleep._tokens = sleep.observe(
        foundation.NSNotificationCenter.defaultCenter(), native
    )
    shortcut = QShortcut(QKeySequence(MINIMIZE_SHORTCUT), window)
    shortcut.activated.connect(sleep.request_minimize)
    _retarget_minimize_button(native, sleep)
    return sleep


def _retarget_minimize_button(native, sleep: GlassSleep) -> None:
    """Make the yellow button call `request_minimize` instead of minimising."""
    try:
        foundation = importlib.import_module("Foundation")

        class MinimizeTarget(foundation.NSObject):
            def minimizeClicked_(self, _sender) -> None:  # noqa: N802
                sleep.request_minimize()

        target = MinimizeTarget.alloc().init()
        button = native.standardWindowButton_(NS_WINDOW_MINIATURIZE_BUTTON)
        button.setTarget_(target)
        button.setAction_("minimizeClicked:")
        sleep._target = target
    except Exception:  # noqa: BLE001 - the button keeps its system behaviour
        return
