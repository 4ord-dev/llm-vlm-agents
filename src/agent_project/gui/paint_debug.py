"""`AGENTIC_DEBUG_PAINT=1`: timestamped window show, state and paint events."""

from __future__ import annotations

import os
import sys
import time

from PySide6.QtCore import QEvent, QObject

from agent_project.consts import GUI_DEBUG_PAINT_ENV

_started = time.perf_counter()


def enabled() -> bool:
    return bool(os.environ.get(GUI_DEBUG_PAINT_ENV))


def log(what: str) -> None:
    """Print one line with the milliseconds since the process started."""
    if not enabled():
        return
    elapsed = (time.perf_counter() - _started) * 1000
    print(f"[paint] {elapsed:9.1f} ms  {what}", file=sys.stderr, flush=True)


class ExposeLogger(QObject):
    """Logs the platform window's expose events (when the OS shows the pixels)."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Expose:
            log("expose")
        return False
