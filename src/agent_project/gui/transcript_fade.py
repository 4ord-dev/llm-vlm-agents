"""The transcript, shown through a transparent fade at the window's top and bottom.

In glass mode the live transcript paints nothing (an effect on the scroll area
swallows its drawing, but it still takes mouse and keys). This widget paints a
cached copy of the viewport instead. The copy has its alpha multiplied by a
vertical ramp: 0 at the window's top border, 1 below the top bar; 1 above the
composer, 0 at the window's bottom border. Nothing is painted in the background
colour, so whatever is behind the window shows through.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QGraphicsEffect,
    QWidget,
)

from agent_project.gui.backdrop import BackdropBlur
from agent_project.gui.edge_dissolve import FULL_ALPHA, edge_alpha
from agent_project.gui.theme import TOKENS

_RESYNC_EVENTS = frozenset({QEvent.Type.Resize, QEvent.Type.Move})


class _LiveRepaintEffect(QGraphicsEffect):
    """Paints nothing, and tells the backdrop whenever the live transcript repaints.

    Qt draws the effect each time any descendant asks for a repaint (a rising
    bubble, a blinking caret, a game grid), so the cached copy never goes stale.
    """

    def __init__(self, parent: QObject, backdrop: BackdropBlur) -> None:
        super().__init__(parent)
        self._backdrop = backdrop

    def draw(self, _painter) -> None:
        self._backdrop.content_repainted()


class TranscriptFade(QWidget):
    """Paints the faded copy of the transcript viewport over the live one."""

    def __init__(
        self,
        body: QWidget,
        source: QAbstractScrollArea,
        backdrop: BackdropBlur,
        *,
        top_control: QWidget,
        bottom_control: QWidget,
    ) -> None:
        super().__init__(body)
        self._body = body
        self._source = source
        self._viewport = source.viewport()
        self._backdrop = backdrop
        self._top_control = top_control
        self._bottom_control = bottom_control
        self._faded: QImage | None = None
        self._faded_key: tuple | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self._viewport.installEventFilter(self)
        body.installEventFilter(self)
        backdrop.register(self, lambda: QRectF(self.rect()), downscale=0, passes=0)
        self.set_active(False)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched in (self._viewport, self._body) and event.type() in _RESYNC_EVENTS:
            self._follow_viewport()
        return False

    def _follow_viewport(self) -> None:
        origin = self._viewport.mapTo(self._body, QPoint(0, 0))
        self.setGeometry(origin.x(), origin.y(), *self._viewport.size().toTuple())

    def set_active(self, active: bool) -> None:
        """Glass: show the faded copy and hide the live viewport; solid: the reverse."""
        if active:
            self._source.setGraphicsEffect(
                _LiveRepaintEffect(self._source, self._backdrop)
            )
            self._follow_viewport()
            self.raise_()
        else:
            self._source.setGraphicsEffect(None)
        self.setVisible(active)
        self._backdrop.invalidate()

    def _window_rows(self) -> tuple[int, int, int]:
        """Window height, the top band and the bottom band, in window rows."""
        window = self.window()
        fade = TOKENS.layout.edge_fade
        return (
            window.height(),
            self._top_control.height() + fade,
            self._bottom_control.height() + fade,
        )

    def ramp_alpha(self, window_row: int) -> int:
        """Opacity (0-255) of the transcript at a row of the window."""
        height, top_band, bottom_band = self._window_rows()
        top = edge_alpha(window_row / max(top_band, 1))
        bottom = edge_alpha((height - 1 - window_row) / max(bottom_band, 1))
        return top * bottom // FULL_ALPHA

    def faded(self, image: QImage) -> QImage:
        """`image` (this widget's size, any pixel ratio) with the ramp on its alpha."""
        ratio = image.devicePixelRatio()
        window = self.window()
        top = self.mapTo(window, QPoint(0, 0)).y()
        rows = image.height()
        ramp = QImage(1, rows, QImage.Format.Format_ARGB32_Premultiplied)
        for row in range(rows):
            alpha = self.ramp_alpha(top + int(row / ratio))
            ramp.setPixel(0, row, alpha << 24)
        result = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(result)
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_DestinationIn
        )
        painter.drawImage(QRectF(0, 0, self.width(), self.height()), ramp)
        painter.end()
        return result

    def _current(self, pixmap: QPixmap) -> QImage:
        window = self.window()
        key = (
            pixmap.cacheKey(),
            self.mapTo(window, QPoint(0, 0)).y(),
            self._window_rows(),
        )
        if key != self._faded_key or self._faded is None:
            self._faded = self.faded(pixmap.toImage())
            self._faded_key = key
        return self._faded

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        pixmap = self._backdrop.pixmap(self)
        if pixmap is None:
            return
        painter = QPainter(self)
        painter.drawImage(0, 0, self._current(pixmap))
        painter.end()
