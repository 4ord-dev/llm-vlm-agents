"""The transcript, shown through a transparent fade at the window's top and bottom.

In glass mode a `_FadeEffect` sits on the transcript scroll area. It takes the
live picture of the area, multiplies its alpha by a vertical ramp (0 at the
window's top border, 1 below the top bar; 1 above the composer, 0 at the
window's bottom border) and draws it. Nothing is painted in the background
colour, so whatever is behind the window shows through. The picture is live, so
a bubble rising, a caret blinking or a panel sliding never shows a stale copy.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QAbstractScrollArea, QGraphicsEffect, QWidget

from agent_project.gui.edge_dissolve import FULL_ALPHA, edge_alpha
from agent_project.gui.theme import TOKENS


class _FadeEffect(QGraphicsEffect):
    """Draws the live source with its alpha multiplied by the cached ramp."""

    def __init__(self, parent: QObject, fade: TranscriptFade) -> None:
        super().__init__(parent)
        self._fade = fade
        self._ramp: QImage | None = None
        self._ramp_key: tuple | None = None

    def draw(self, painter: QPainter) -> None:
        device = Qt.CoordinateSystem.DeviceCoordinates
        pixmap = self.sourcePixmap(device)
        if pixmap.isNull():
            return
        offset = self.sourceBoundingRect(device).topLeft().toPoint()
        ratio = pixmap.devicePixelRatio()
        rows = pixmap.height()
        key = (rows, ratio, *self._fade.window_geometry())
        if key != self._ramp_key or self._ramp is None:
            self._ramp = self._fade.ramp_image(rows, ratio)
            self._ramp_key = key
        faded = QPixmap(pixmap)
        shaper = QPainter(faded)
        shaper.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_DestinationIn
        )
        shaper.drawImage(QRectF(0, 0, faded.width(), rows), self._ramp)
        shaper.end()
        painter.save()
        painter.setWorldTransform(QTransform())
        painter.drawPixmap(offset, faded)
        painter.restore()


class TranscriptFade(QObject):
    """Owns the fade effect of the transcript and the ramp it uses."""

    def __init__(
        self,
        source: QAbstractScrollArea,
        *,
        top_control: QWidget,
        bottom_control: QWidget,
    ) -> None:
        super().__init__(source)
        self._source = source
        self._top_control = top_control
        self._bottom_control = bottom_control

    def set_active(self, active: bool) -> None:
        """Glass: fade the live transcript; solid: show it as it is."""
        self._source.setGraphicsEffect(
            _FadeEffect(self._source, self) if active else None
        )

    def window_geometry(self) -> tuple[int, int, int, int]:
        """What the ramp depends on: the area's window row, window height, bands."""
        window = self._source.window()
        fade = TOKENS.layout.edge_fade
        return (
            self._source.mapTo(window, QPoint(0, 0)).y(),
            window.height(),
            self._top_control.height() + fade,
            self._bottom_control.height() + fade,
        )

    def ramp_alpha(self, window_row: int) -> int:
        """Opacity (0-255) of the transcript at a row of the window."""
        _top, height, top_band, bottom_band = self.window_geometry()
        top = edge_alpha(window_row / max(top_band, 1))
        bottom = edge_alpha((height - 1 - window_row) / max(bottom_band, 1))
        return top * bottom // FULL_ALPHA

    def ramp_image(self, rows: int, ratio: float) -> QImage:
        """A 1 x `rows` image whose alpha is the ramp, one pixel per device row."""
        top = self.window_geometry()[0]
        ramp = QImage(1, rows, QImage.Format.Format_ARGB32_Premultiplied)
        for row in range(rows):
            ramp.setPixel(0, row, self.ramp_alpha(top + int(row / ratio)) << 24)
        return ramp

    def faded(self, image: QImage) -> QImage:
        """`image` (the scroll area's size) with the ramp on its alpha."""
        result = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        ramp = self.ramp_image(image.height(), image.devicePixelRatio())
        painter = QPainter(result)
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_DestinationIn
        )
        painter.drawImage(QRectF(0, 0, result.width(), result.height()), ramp)
        painter.end()
        return result
