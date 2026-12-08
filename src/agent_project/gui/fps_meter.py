"""`AGENTIC_DEBUG_FPS=1`: print frames per animation and the worst frame time."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable

from agent_project.consts import GUI_DEBUG_FPS_ENV, GUI_MS_PER_S


def enabled() -> bool:
    return bool(os.environ.get(GUI_DEBUG_FPS_ENV))


class Meter:
    """Times the gaps between the setter calls of one animation."""

    def __init__(self, label: str) -> None:
        self.label = label
        self.frames = 0
        self.worst_ms = 0.0
        self._started = time.perf_counter()
        self._last = self._started

    def frame(self) -> None:
        now = time.perf_counter()
        self.frames += 1
        if self.frames > 1:
            self.worst_ms = max(self.worst_ms, (now - self._last) * GUI_MS_PER_S)
        self._last = now

    def report(self) -> str:
        seconds = max(self._last - self._started, 1e-9)
        fps = self.frames / seconds
        return (
            f"[fps] {self.label}: {self.frames} frames, {fps:.0f} fps, "
            f"worst frame {self.worst_ms:.1f} ms"
        )


def measured(
    label: str, setter: Callable[[float], None]
) -> tuple[Callable[[float], None], Callable[[], None]]:
    """Wrap an animation setter; the second function prints the result."""
    meter = Meter(label)

    def step(value: float) -> None:
        meter.frame()
        setter(value)

    def done() -> None:
        print(meter.report(), file=sys.stderr, flush=True)

    return step, done
