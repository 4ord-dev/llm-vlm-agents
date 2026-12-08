"""Static alpha mask that fades a scroll viewport under the top bar and composer."""

from __future__ import annotations

from PySide6.QtGui import QBrush, QColor, QLinearGradient
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from agent_project.gui.theme import TOKENS

_OPAQUE = 255
_CLEAR = 0


class EdgeFade:
    """One never-animated opacity mask on a viewport; stops follow the overlays."""

    def __init__(self, viewport: QWidget) -> None:
        self._viewport = viewport
        self._effect = QGraphicsOpacityEffect(viewport)
        viewport.setGraphicsEffect(self._effect)
        self._insets = (0, 0)

    def set_insets(self, top: int, bottom: int) -> None:
        """Heights (px) of the overlays covering the top and bottom of the view."""
        self._insets = (top, bottom)
        self.refresh()

    def refresh(self) -> None:
        height = self._viewport.height()
        if height <= 0:
            return
        top, bottom = self._insets
        fade = TOKENS.layout.edge_fade
        top_full = min((top + fade) / height, 0.5)
        bottom_full = max(1.0 - bottom / height, top_full)
        bottom_clear = min(bottom_full + fade / height, 1.0)
        gradient = QLinearGradient(0, 0, 0, height)
        gradient.setColorAt(0.0, QColor(0, 0, 0, _CLEAR))
        gradient.setColorAt(top_full, QColor(0, 0, 0, _OPAQUE))
        gradient.setColorAt(bottom_full, QColor(0, 0, 0, _OPAQUE))
        gradient.setColorAt(bottom_clear, QColor(0, 0, 0, _CLEAR))
        gradient.setColorAt(1.0, QColor(0, 0, 0, _CLEAR))
        self._effect.setOpacityMask(QBrush(gradient))
