"""A box that shows one picture fitted, and zooms and pans it on request."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QMouseEvent,
    QNativeGestureEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from agent_project.gui.zoom_consts import (
    BADGE_FILL,
    BADGE_MARGIN_PX,
    BADGE_MS,
    BADGE_PAD_PX,
    BADGE_RADIUS_PX,
    BADGE_TEXT,
    CHECK_DARK,
    CHECK_LIGHT,
    CHECK_TILE_PX,
    HALF,
    PERCENT,
    SCALE_ACTUAL,
    SCALE_EPSILON,
    SCALE_MAX,
    SCALE_MIN,
    WHEEL_ZOOM_BASE,
)


def _checker_brush() -> QBrush:
    """Two greys in a chessboard, so see-through pixels are easy to tell."""
    tile = CHECK_TILE_PX
    pixmap = QPixmap(tile * HALF, tile * HALF)
    pixmap.fill(QColor(*CHECK_LIGHT))
    painter = QPainter(pixmap)
    dark = QColor(*CHECK_DARK)
    painter.fillRect(0, 0, tile, tile, dark)
    painter.fillRect(tile, tile, tile, tile, dark)
    painter.end()
    return QBrush(pixmap)


class ZoomView(QWidget):
    """Subclasses say how big the picture is and how to paint it into a rectangle.

    It opens fitted, centred, with the aspect ratio kept. Zoom keeps the point
    under the pointer still. A drag pans, but only when the picture is larger
    than the box.
    """

    def __init__(self) -> None:
        super().__init__()
        self._fitted = True
        self._scale = SCALE_ACTUAL
        self._pan = QPointF()
        self._dragging_from: QPointF | None = None
        self._badge = ""
        self._checker = _checker_brush()
        self._badge_timer = QTimer(self)
        self._badge_timer.setSingleShot(True)
        self._badge_timer.setInterval(BADGE_MS)
        self._badge_timer.timeout.connect(self._hide_badge)

    # ---- for subclasses ---------------------------------------------------

    def content_size(self) -> QSizeF:
        """The natural size of the picture. Empty means nothing to show."""
        raise NotImplementedError

    def paint_content(self, painter: QPainter, target: QRectF) -> None:
        """Draw the whole picture into `target`."""
        raise NotImplementedError

    # ---- zoom -------------------------------------------------------------

    def is_fitted(self) -> bool:
        return self._fitted

    def scale(self) -> float:
        """Screen pixels per picture pixel right now."""
        if self._fitted:
            return self.fit_scale()
        return self._scale

    def fit_scale(self) -> float:
        size = self.content_size()
        if size.isEmpty() or self.width() <= 0 or self.height() <= 0:
            return SCALE_ACTUAL
        return min(self.width() / size.width(), self.height() / size.height())

    def fit(self) -> None:
        """Show the whole picture, centred."""
        self._fitted = True
        self._pan = QPointF()
        self._announce()

    def actual_size(self) -> None:
        """One picture pixel per screen pixel, centred."""
        self._fitted = False
        self._scale = SCALE_ACTUAL
        self._pan = QPointF()
        self._announce()

    def zoom_by(self, factor: float, anchor: QPointF | None = None) -> None:
        """Multiply the scale, keeping the picture point under `anchor` still."""
        before = self.scale()
        after = min(SCALE_MAX, max(SCALE_MIN, before * factor))
        if abs(after - before) < SCALE_EPSILON * before:
            return
        centre = QPointF(self.width(), self.height()) / HALF
        point = (anchor if anchor is not None else centre) - centre
        self._fitted = False
        self._scale = after
        self._pan = point - (point - self._pan) * (after / before)
        self._clamp_pan()
        self._announce()

    def can_pan(self) -> bool:
        """The picture is bigger than the box in at least one direction."""
        size = self.content_size() * self.scale()
        return size.width() > self.width() or size.height() > self.height()

    def badge_text(self) -> str:
        """The zoom level while it is on show, else an empty string."""
        return self._badge

    def _announce(self) -> None:
        self._clamp_pan()
        self._badge = f"{round(self.scale() * PERCENT)}%"
        self._badge_timer.start()
        self._update_cursor()
        self.update()

    def _hide_badge(self) -> None:
        self._badge = ""
        self.update()

    def _clamp_pan(self) -> None:
        size = self.content_size() * self.scale()
        reach_x = max(0.0, (size.width() - self.width()) / HALF)
        reach_y = max(0.0, (size.height() - self.height()) / HALF)
        self._pan = QPointF(
            min(reach_x, max(-reach_x, self._pan.x())),
            min(reach_y, max(-reach_y, self._pan.y())),
        )

    def _update_cursor(self) -> None:
        shape = (
            Qt.CursorShape.OpenHandCursor
            if self.can_pan()
            else Qt.CursorShape.ArrowCursor
        )
        self.setCursor(shape)

    # ---- events -----------------------------------------------------------

    def target_rect(self) -> QRectF:
        """Where the picture lands inside the box."""
        size = self.content_size() * self.scale()
        rect = QRectF(QPointF(), size)
        rect.moveCenter(QPointF(self.width(), self.height()) / HALF + self._pan)
        return rect

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        if self.content_size().isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        target = self.target_rect()
        painter.setBrushOrigin(target.topLeft())
        painter.fillRect(target, self._checker)
        self.paint_content(painter, target)
        if self._badge:
            self._paint_badge(painter)
        painter.end()

    def _paint_badge(self, painter: QPainter) -> None:
        metrics = painter.fontMetrics()
        pad = BADGE_PAD_PX
        box = QRectF(
            BADGE_MARGIN_PX,
            BADGE_MARGIN_PX,
            metrics.horizontalAdvance(self._badge) + pad * HALF,
            metrics.height() + pad,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*BADGE_FILL))
        painter.drawRoundedRect(box, BADGE_RADIUS_PX, BADGE_RADIUS_PX)
        painter.setPen(QColor(*BADGE_TEXT))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self._badge)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._clamp_pan()
        self._update_cursor()

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 - Qt naming
        delta = event.angleDelta().y()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_by(WHEEL_ZOOM_BASE**delta, event.position())
            event.accept()
            return
        if not self.can_pan():
            event.ignore()
            return
        step = event.pixelDelta()
        if step.isNull():
            step = event.angleDelta()
        self._pan += QPointF(step)
        self._clamp_pan()
        self.update()
        event.accept()

    def event(self, event: QEvent) -> bool:
        if isinstance(event, QNativeGestureEvent):
            if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                self.zoom_by(1.0 + event.value(), event.position())
                return True
        return super().event(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        if event.button() != Qt.MouseButton.LeftButton or not self.can_pan():
            super().mousePressEvent(event)
            return
        self._dragging_from = event.position()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        start = self._dragging_from
        if start is None:
            super().mouseMoveEvent(event)
            return
        self._pan += event.position() - start
        self._dragging_from = event.position()
        self._clamp_pan()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        if self._dragging_from is None:
            super().mouseReleaseEvent(event)
            return
        self._dragging_from = None
        self._update_cursor()
