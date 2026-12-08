"""One shared timer for every repeating paint animation, at the screen's rate."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from agent_project.consts import GUI_FRAME_FALLBACK_HZ, GUI_MS_PER_S


class FrameClock(QObject):
    """Ticks once per screen refresh while at least one widget listens."""

    tick = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._listeners = 0
        self._timer = QTimer(self)
        self._timer.setTimerType(self._timer.timerType().PreciseTimer)
        self._timer.timeout.connect(self.tick)

    def subscribe(self, callback: Callable[[], None]) -> None:
        """Call `callback` every frame until `unsubscribe`."""
        self.tick.connect(callback)
        self._listeners += 1
        if self._listeners == 1:
            self._timer.start(_frame_ms())

    def unsubscribe(self, callback: Callable[[], None]) -> None:
        """Stop calling `callback`; the timer stops with the last listener."""
        try:
            self.tick.disconnect(callback)
        except RuntimeError:
            return
        self._listeners = max(self._listeners - 1, 0)
        if self._listeners == 0:
            self._timer.stop()

    def listeners(self) -> int:
        return self._listeners


def _frame_ms() -> int:
    screen = QGuiApplication.primaryScreen()
    hertz = screen.refreshRate() if screen is not None else 0
    return round(GUI_MS_PER_S / (hertz or GUI_FRAME_FALLBACK_HZ))


_clock: list[FrameClock] = []


def frame_clock() -> FrameClock:
    """The process-wide clock."""
    if not _clock:
        _clock.append(FrameClock())
    return _clock[0]
