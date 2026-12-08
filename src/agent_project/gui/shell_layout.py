"""Places the rail, the side panel and the chat column by hand.

The side panel never takes part in a Qt layout: sliding it moves a clip
container (cheap), and the chat column's left edge follows at most every
`GUI_SHELL_RELAYOUT_MS`, so bubbles are not re-wrapped on every frame.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, QRect
from PySide6.QtWidgets import QWidget

from agent_project.consts import GUI_SHELL_RELAYOUT_MS, GUI_SHELL_SLIDE_MS
from agent_project.gui.motion import animate
from agent_project.gui.theme import TOKENS

REVEAL_KEY = "dock-reveal"
_MS_PER_S = 1000


class ShellLayout(QObject):
    """Geometry of the three top-level panels of the chat window."""

    def __init__(
        self, window: QWidget, rail: QWidget, dock: QWidget, column: QWidget
    ) -> None:
        super().__init__(window)
        self._window = window
        self._rail = rail
        self._dock = dock
        self._column = column
        self._clip = QWidget(window)
        dock.setParent(self._clip)
        self._top = TOKENS.spacing.md
        self._reveal = 1.0
        self._last_column_at = 0.0

    @property
    def reveal(self) -> float:
        """0 = panel closed, 1 = fully open."""
        return self._reveal

    def is_open(self) -> bool:
        return self._reveal > 0.0

    def set_top_inset(self, top: int) -> None:
        """The rail starts below the traffic lights; the panel matches it."""
        self._top = top
        self.relayout()

    def set_open(self, opened: bool) -> None:
        """Slide the panel in or out; an animation in progress is interrupted."""
        target = 1.0 if opened else 0.0
        if opened:
            self._dock.show()
            self._clip.show()
        animate(
            self._clip,
            self._reveal,
            target,
            self._set_reveal,
            GUI_SHELL_SLIDE_MS,
            on_done=self._finish,
            key=REVEAL_KEY,
        )

    def _set_reveal(self, value: float) -> None:
        self._reveal = value
        self._place_dock()
        now = time.monotonic() * _MS_PER_S
        if now - self._last_column_at >= GUI_SHELL_RELAYOUT_MS:
            self._last_column_at = now
            self._place_column()

    def _finish(self) -> None:
        self._place_dock()
        self._place_column()
        if self._reveal <= 0.0:
            self._dock.hide()
            self._clip.hide()

    def relayout(self) -> None:
        gap = TOKENS.spacing.md
        height = self._window.height()
        rail_width = self._rail.width()
        self._rail.setGeometry(gap, self._top, rail_width, height - self._top - gap)
        self._place_dock()
        self._place_column()

    def _left(self) -> int:
        gap = TOKENS.spacing.md
        return gap + self._rail.width() + gap

    def _place_dock(self) -> None:
        gap = TOKENS.spacing.md
        height = self._window.height() - self._top - gap
        full = self._dock.width()
        self._clip.setGeometry(
            QRect(self._left(), self._top, round(full * self._reveal), height)
        )
        self._dock.setGeometry(0, 0, full, height)

    def _place_column(self) -> None:
        gap = TOKENS.spacing.md
        x = self._left() + round((self._dock.width() + gap) * self._reveal)
        width = self._window.width() - gap - x
        self._column.setGeometry(x, 0, max(width, 0), self._window.height() - gap)
