"""Places the rail, the side panel and the chat column by hand.

The side panel never takes part in a Qt layout: sliding it moves a clip
container (cheap). Every frame the chat column's x and width change together, so
the column is always where it will end up and nothing snaps at the end.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QRect
from PySide6.QtWidgets import QWidget

from agent_project.consts import GUI_SHELL_SLIDE_MS
from agent_project.gui.motion import animate
from agent_project.gui.theme import TOKENS

REVEAL_KEY = "dock-reveal"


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
        self._rail_top = TOKENS.spacing.md
        self._reveal = 1.0
        self.hold_blur: Callable[[bool], None] = lambda _held: None

    @property
    def reveal(self) -> float:
        """0 = panel closed, 1 = fully open."""
        return self._reveal

    def is_open(self) -> bool:
        return self._reveal > 0.0

    def set_top_inset(self, top: int) -> None:
        """The toolbar rail starts below the traffic lights; the side panel does not."""
        self._rail_top = top
        self.relayout()

    def set_open(self, opened: bool) -> None:
        """Slide the panel in or out; an animation in progress is interrupted."""
        target = 1.0 if opened else 0.0
        if not self._window.isVisible():
            self._set_reveal(target)
            self._finish_without_hold(opened)
            return
        self.hold_blur(True)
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
        """One frame: the panel and the column move and stretch together."""
        self._reveal = value
        self._place_dock()
        self._place_column()

    def _column_x(self) -> int:
        return self._left() + round(
            (self._dock.width() + TOKENS.spacing.md) * self._reveal
        )

    def _finish_without_hold(self, opened: bool) -> None:
        """Before the first show nothing slides: the panel just takes its state."""
        if opened:
            self._dock.show()
            self._clip.show()
        self._finish()

    def _finish(self) -> None:
        self.hold_blur(False)
        if self._reveal <= 0.0:
            self._dock.hide()
            self._clip.hide()

    def relayout(self) -> None:
        gap = TOKENS.spacing.md
        height = self._window.height()
        rail_width = self._rail.width()
        top = max(self._rail_top, gap)
        self._rail.setGeometry(gap, top, rail_width, height - top - gap)
        self._place_dock()
        self._place_column()

    def _left(self) -> int:
        gap = TOKENS.spacing.md
        return gap + self._rail.width() + gap

    def _place_dock(self) -> None:
        gap = TOKENS.spacing.md
        height = self._window.height() - 2 * gap
        full = self._dock.width()
        self._clip.setGeometry(
            QRect(self._left(), gap, round(full * self._reveal), height)
        )
        self._dock.setGeometry(0, 0, full, height)

    def _place_column(self) -> None:
        gap = TOKENS.spacing.md
        x = self._column_x()
        width = self._window.width() - gap - x
        self._column.setGeometry(x, 0, max(width, 0), self._window.height())
