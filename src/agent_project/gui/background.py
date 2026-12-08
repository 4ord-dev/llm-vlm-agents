"""Run a blocking call off the UI thread and get its result back on it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from agent_project.devices.backends.base import BackendError
from agent_project.ports.backends.base import PortsError


class _Done(QObject):
    finished = Signal(object, str)


class _Job(QRunnable):
    def __init__(self, work: Callable[[], Any], done: _Done) -> None:
        super().__init__()
        self._work = work
        self._done = done

    def run(self) -> None:
        try:
            result = self._work()
        except (BackendError, PortsError) as error:
            self._done.finished.emit(None, str(error))
            return
        self._done.finished.emit(result, "")


_alive: set[_Done] = set()


def run_in_background(
    work: Callable[[], Any], on_done: Callable[[Any, str], None]
) -> None:
    """Run `work` in the pool; `on_done(result, error)` is called on the UI thread."""
    done = _Done()
    _alive.add(done)

    def finish(result: Any, error: str) -> None:
        _alive.discard(done)
        on_done(result, error)

    done.finished.connect(finish)
    QThreadPool.globalInstance().start(_Job(work, done))
