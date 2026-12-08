"""Run a blocking call off the UI thread and get its result back on it."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal

from agent_project.bluetooth.backends.base import BluetoothError
from agent_project.consts import GUI_JOB_TIMED_OUT, GUI_JOB_UNEXPECTED
from agent_project.devices.backends.base import BackendError
from agent_project.ports.backends.base import PortsError

logger = logging.getLogger(__name__)
_MS_PER_S = 1000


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
        except (BackendError, PortsError, BluetoothError) as error:
            self._done.finished.emit(None, str(error))
            return
        except Exception as error:  # noqa: BLE001 - a job must always report back
            logger.exception("background job failed")
            self._done.finished.emit(None, GUI_JOB_UNEXPECTED.format(message=error))
            return
        self._done.finished.emit(result, "")


_alive: set[_Done] = set()


def run_in_background(
    work: Callable[[], Any],
    on_done: Callable[[Any, str], None],
    timeout_s: float | None = None,
) -> None:
    """Run `work` in the pool; `on_done(result, error)` is called on the UI thread.

    With `timeout_s` a watchdog settles the job as timed out and ignores a late
    result, so a hanging backend can never leave a button disabled.
    """
    done = _Done()
    _alive.add(done)
    settled = False
    watchdog = QTimer(done)
    watchdog.setSingleShot(True)

    def finish(result: Any, error: str) -> None:
        nonlocal settled
        if settled:
            return
        settled = True
        watchdog.stop()
        _alive.discard(done)
        on_done(result, error)

    done.finished.connect(finish)
    if timeout_s is not None:
        watchdog.timeout.connect(lambda: finish(None, GUI_JOB_TIMED_OUT))
        watchdog.start(round(timeout_s * _MS_PER_S))
    QThreadPool.globalInstance().start(_Job(work, done))
