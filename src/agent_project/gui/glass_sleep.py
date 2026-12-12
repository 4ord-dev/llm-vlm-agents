"""The glass sleeps when the window is minimised and wakes when it comes back.

macOS shows one flat grey glass frame when it swaps its minimise snapshot for the
live window. So grey is made the intended state around minimise and restore: the
glass dims over a neutral base before the window goes away, and brightens again
a moment after it is back and key.
"""

from __future__ import annotations

import importlib
import time
from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QObject, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    GLASS_PARK_PROBE_MS,
    GLASS_RETURN_WINDOW_MS,
    GLASS_SLEEP_MAX_MS,
    GLASS_SLEEP_MS,
    GLASS_WAKE_DELAY_DOCK_MS,
    GLASS_WAKE_DELAY_SM_MS,
    GLASS_WAKE_MS,
    GUI_MS_PER_S,
    NATIVE_DID_DEMINIATURIZE,
    NS_WINDOW_MINIATURIZE_BUTTON,
    NS_WINDOW_OCCLUSION_VISIBLE,
)
from agent_project.gui import paint_debug
from agent_project.gui.motion import animate

NATIVE_BECOME_KEY = "NSWindowDidBecomeKeyNotification"
NATIVE_RESIGN_KEY = "NSWindowDidResignKeyNotification"
NATIVE_OCCLUSION = "NSWindowDidChangeOcclusionStateNotification"
NATIVE_RESIGN_ACTIVE = "NSApplicationDidResignActiveNotification"
SLEEP_KEY = "glass-sleep"
MINIMIZE_SHORTCUT = "Ctrl+M"
STAGE_MANAGER_DOMAIN = "com.apple.WindowManager"
STAGE_MANAGER_KEY = "GloballyEnabled"


class GlassSleep(QObject):
    """Level 0 is today's look, level 1 is asleep (glass out, grey base in)."""

    def __init__(
        self,
        window: QWidget,
        *,
        set_level: Callable[[float], None],
        miniaturize: Callable[[], None],
        stage_manager: Callable[[], bool],
        is_key: Callable[[], bool] = lambda: True,
        is_occluded: Callable[[], bool] = lambda: False,
    ) -> None:
        super().__init__(window)
        self._window = window
        self._set_level = set_level
        self._miniaturize = miniaturize
        self._stage_manager = stage_manager
        self._is_key = is_key
        self._is_occluded = is_occluded
        self._parked_by_sm = False
        self._level = 0.0
        self._minimized_by_us = False
        self._waking = False
        self._gen = 0
        self._wake_gen = 0
        self._probe_gen = 0
        self._resigned_at: float | None = None
        self._saw_occlusion_since_resign = False
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.timeout.connect(self._wake_from_timer)
        self._wake_timer = QTimer(self)
        self._wake_timer.setSingleShot(True)
        self._wake_timer.timeout.connect(self._wake_from_timer)
        self._probe = QTimer(self)
        self._probe.setSingleShot(True)
        self._probe.timeout.connect(self._probe_park)

    @property
    def level(self) -> float:
        return self._level

    def _apply(self, value: float) -> None:
        self._level = value
        self._set_level(value)

    def request_minimize(self) -> None:
        """Dim the glass, then minimise; macOS snapshots the dimmed window."""
        self._bump()
        self._stop_wake()
        if self._minimized_by_us:
            return
        self._minimized_by_us = True
        self._log("glass: sleep start")
        gen = self._gen
        self._fade_to_grey(lambda: self._slept(gen))

    def _fade_to_grey(self, on_done: Callable[[], None] | None) -> None:
        animate(
            self,
            self._level,
            1.0,
            self._apply,
            GLASS_SLEEP_MS,
            on_done=on_done,
            key=SLEEP_KEY,
            easing=QEasingCurve.Type.InOutSine,
        )

    def on_resign_key(self) -> None:
        """Stage Manager parks a window without minimising it: grey it ourselves."""
        self._bump()
        if self._minimized_by_us or not self._stage_manager():
            self._check_parked()
            return
        self._resigned_at = time.monotonic()
        self._saw_occlusion_since_resign = False
        self._probe_gen = self._gen
        self._probe.start(GLASS_PARK_PROBE_MS)
        self._check_parked()

    def on_resign_active(self) -> None:
        """Stage Manager switches the app away with no occlusion: grey it now."""
        self._bump()
        if not self._stage_manager() or self._minimized_by_us or self._parked_by_sm:
            return
        self._stop_wake()
        self._waking = False
        self._parked_by_sm = True
        self._log("glass: parked on app deactivate")
        gen = self._gen
        self._fade_to_grey(lambda: self._ignore_stale(gen))

    def on_occlusion_changed(self) -> None:
        """Parked windows turn occluded; coming back turns them visible again."""
        self._bump()
        if self._resigned_at is not None:
            self._saw_occlusion_since_resign = True
        if self._parked_by_sm and not self._is_occluded():
            if self._is_key() and not self._waking:
                self._schedule_wake(GLASS_WAKE_DELAY_SM_MS, "occlusion")
            return
        self._check_parked()

    def _check_parked(self) -> None:
        if self._minimized_by_us:
            return
        if self._is_key() or not self._is_occluded() or not self._stage_manager():
            return
        timer_live = self._wake_timer.isActive() or self._watchdog.isActive()
        pending = self._waking or timer_live
        if self._parked_by_sm and not pending:
            return
        self._stop_wake()
        self._waking = False
        self._parked_by_sm = True
        self._log("glass: parked by Stage Manager, sleep start")
        gen = self._gen
        self._fade_to_grey(lambda: self._ignore_stale(gen))

    def _slept(self, gen: int) -> None:
        if gen != self._gen:
            return
        self._log("glass: sleep done")
        self._miniaturize()

    def on_deminiaturize(self) -> None:
        """Dock restore: no native grey frame, so the glass wakes at once."""
        self._bump()
        self._probe.stop()
        if self._minimized_by_us:
            self._schedule_wake(GLASS_WAKE_DELAY_DOCK_MS, "deminiaturize")

    def on_become_key(self) -> None:
        """Key can arrive before deminiaturize, so Stage Manager decides the wait."""
        self._bump()
        self._probe.stop()
        if self._should_snap_grey():
            self._apply(1.0)
            self._parked_by_sm = True
            self._waking = False
            self._log("glass: return snap")
            self._schedule_wake(GLASS_WAKE_DELAY_SM_MS, "becomeKey")
            return
        if self._parked_by_sm:
            self._schedule_wake(GLASS_WAKE_DELAY_SM_MS, "becomeKey")
            return
        if self._minimized_by_us:
            delay = GLASS_WAKE_DELAY_SM_MS if self._stage_manager() else 0
            self._schedule_wake(delay, "becomeKey")
            return
        if self._level > 0.0 and not self._waking:
            self._wake_now(self._gen)

    def _schedule_wake(self, delay_ms: int, src: str) -> None:
        self._wake_gen = self._gen
        self._stop_wake()
        kind = "dock" if delay_ms <= 0 else "stage"
        self._log(f"glass: wake scheduled kind={kind} delay={delay_ms} src={src}")
        self._watchdog.start(GLASS_SLEEP_MAX_MS)
        if delay_ms <= 0:
            self._wake_now(self._wake_gen)
            return
        self._wake_timer.start(delay_ms)

    def _wake_from_timer(self) -> None:
        self._wake_now(self._wake_gen)

    def _wake_now(self, gen: int) -> None:
        if gen != self._gen:
            return
        self._stop_wake()
        self._minimized_by_us = False
        self._parked_by_sm = False
        if self._level <= 0.0:
            return
        self._log("glass: wake start")
        self._waking = True
        animate(
            self,
            self._level,
            0.0,
            self._apply,
            GLASS_WAKE_MS,
            on_done=lambda: self._woke(gen),
            key=SLEEP_KEY,
            easing=QEasingCurve.Type.InOutSine,
        )

    def _woke(self, gen: int) -> None:
        if gen != self._gen:
            return
        self._waking = False
        self._log("glass: wake done")

    def _should_snap_grey(self) -> bool:
        """The native grey frame is already up, and our fade never started."""
        if not self._stage_manager() or self._level > 0.0:
            return False
        if self._resigned_at is None or not self._saw_occlusion_since_resign:
            return False
        elapsed_ms = (time.monotonic() - self._resigned_at) * GUI_MS_PER_S
        return elapsed_ms <= GLASS_RETURN_WINDOW_MS

    def _probe_park(self) -> None:
        if self._probe_gen != self._gen:
            return
        self._check_parked()

    def _bump(self) -> None:
        self._gen += 1

    def _stop_wake(self) -> None:
        self._wake_timer.stop()
        self._watchdog.stop()

    def _ignore_stale(self, gen: int) -> None:
        """Park fade finished. A newer event owns the glass, so do nothing."""
        if gen != self._gen:
            return

    def _log(self, text: str) -> None:
        paint_debug.log(f"{text} gen={self._gen}")

    def _on_native(self, name: str, native) -> None:
        self._log(f"glass: native {name} {_occlusion_note(native)}")
        if name == "resignKey":
            self.on_resign_key()
            return
        self.on_occlusion_changed()

    def observe(self, center, native) -> list[object]:
        """Listen for the notifications that sleep and wake the glass.

        Resign-active is posted by NSApp, so its object is nil, not the window.
        """
        handlers = {
            NATIVE_DID_DEMINIATURIZE: (native, lambda _n: self.on_deminiaturize()),
            NATIVE_BECOME_KEY: (native, lambda _n: self.on_become_key()),
            NATIVE_RESIGN_KEY: (native, lambda _n: self._on_native("resignKey", native)),
            NATIVE_OCCLUSION: (native, lambda _n: self._on_native("occlusion", native)),
            NATIVE_RESIGN_ACTIVE: (None, lambda _n: self.on_resign_active()),
        }
        return [
            center.addObserverForName_object_queue_usingBlock_(
                name, source, None, handler
            )
            for name, (source, handler) in handlers.items()
        ]


def _occlusion_note(native) -> str:
    try:
        return f"occlusion={native.occlusionState()} mini={native.isMiniaturized()}"
    except Exception:  # noqa: BLE001 - the note is only for the debug ledger
        return "occlusion=?"


def stage_manager_enabled(foundation) -> bool:
    """True when macOS Stage Manager is on; a missing key means off."""
    defaults = foundation.NSUserDefaults.alloc().initWithSuiteName_(
        STAGE_MANAGER_DOMAIN
    )
    return bool(defaults.boolForKey_(STAGE_MANAGER_KEY))


def install_glass_sleep(window, glass):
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

    sleep = GlassSleep(
        window,
        set_level=window.set_sleep_level,
        miniaturize=lambda: native.miniaturize_(None),
        stage_manager=lambda: stage_manager_enabled(foundation),
        is_key=lambda: bool(native.isKeyWindow()),
        is_occluded=lambda: not (native.occlusionState() & NS_WINDOW_OCCLUSION_VISIBLE),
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
