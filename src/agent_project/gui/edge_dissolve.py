"""Content that dissolves into transparency at the window's top and bottom edges.

The overlay erases what is painted under it with `DestinationOut`, so a translucent
window shows the desktop (and native glass) through the faded content. Where the
window is not translucent it paints the real background colour instead, with the
same curve, so there is never a dark band.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from agent_project.gui.theme import TOKENS, qt_color

RAMP_STOPS = 9
FULL_ALPHA = 255


def smoothstep(value: float) -> float:
    """0 at 0, 1 at 1, flat at both ends."""
    return value * value * (3.0 - 2.0 * value)


def edge_alpha(distance: float) -> int:
    """How much to erase at `distance` (0 = window edge, 1 = inner end)."""
    return round(FULL_ALPHA * (1.0 - smoothstep(min(max(distance, 0.0), 1.0))))


class EdgeDissolve(QWidget):
    """A mouse-transparent strip that fades the content under it away."""

    def __init__(
        self,
        parent: QWidget,
        *,
        at_top: bool,
        transparent_of: Callable[[], bool],
        solid_of: Callable[[], bool],
    ) -> None:
        super().__init__(parent)
        self._at_top = at_top
        self._transparent_of = transparent_of
        self._solid_of = solid_of
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def _distance_at(self, row: int) -> float:
        """0 at the window edge, 1 at the inner end of the strip."""
        span = max(self.height() - 1, 1)
        return row / span if self._at_top else 1.0 - row / span

    def _background_at(self, row: int) -> QColor:
        """The window's own background at this row, for the opaque fallback."""
        if self._solid_of():
            return qt_color(TOKENS.solid_bg)
        window = self.window()
        height = max(window.height() - 1, 1)
        ratio = min(max(self.mapTo(window, QPoint(0, row)).y() / height, 0.0), 1.0)
        top, bottom = TOKENS.bg_top, TOKENS.bg_bottom
        return QColor(
            *(
                round(a + (b - a) * ratio)
                for a, b in zip(top[:3], bottom[:3], strict=True)
            )
        )

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        transparent = self._transparent_of()
        gradient = QLinearGradient(0, 0, 0, self.height())
        for step in range(RAMP_STOPS):
            at = step / (RAMP_STOPS - 1)
            row = round(at * (self.height() - 1))
            alpha = edge_alpha(self._distance_at(row))
            colour = QColor(0, 0, 0) if transparent else self._background_at(row)
            colour.setAlpha(alpha)
            gradient.setColorAt(at, colour)
        painter = QPainter(self)
        if transparent:
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_DestinationOut
            )
        painter.fillRect(self.rect(), gradient)
        painter.end()
