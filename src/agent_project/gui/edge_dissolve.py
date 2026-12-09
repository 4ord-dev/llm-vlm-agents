"""Dark fades at the window's top and bottom borders, edge to edge.

Each strip is a child of the window and paints the window's own background colour
with a smoothstep ramp: opaque at the window border, clear at the inner end. The
bottom strip is the top one mirrored.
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
    """How opaque the fade is at `distance` (0 = window border, 1 = inner end)."""
    return round(FULL_ALPHA * (1.0 - smoothstep(min(max(distance, 0.0), 1.0))))


class EdgeDissolve(QWidget):
    """A mouse-transparent strip that fades the content under it to the background."""

    def __init__(
        self,
        parent: QWidget,
        *,
        at_top: bool,
        solid_of: Callable[[], bool],
    ) -> None:
        super().__init__(parent)
        self._at_top = at_top
        self._solid_of = solid_of
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def _background_at(self, row: int) -> QColor:
        """The window's own background at this row."""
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
        gradient = QLinearGradient(0, 0, 0, self.height())
        for step in range(RAMP_STOPS):
            at = step / (RAMP_STOPS - 1)
            distance = at if self._at_top else 1.0 - at
            colour = self._background_at(round(at * (self.height() - 1)))
            colour.setAlpha(edge_alpha(distance))
            gradient.setColorAt(at, colour)
        painter = QPainter(self)
        painter.fillRect(self.rect(), gradient)
        painter.end()
