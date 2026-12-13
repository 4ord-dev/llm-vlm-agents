"""Clickable attachment tiles for the desktop composer."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolTip, QWidget

from agent_project.attachments import is_image_path, is_video_path
from agent_project.consts import (
    GUI_ATTACH_HOVER_SHADE,
    GUI_ATTACH_REMOVE_DIAMETER_PX,
    GUI_ATTACH_REMOVE_FILL,
    GUI_ATTACH_REMOVE_GLYPH_PX,
    GUI_ATTACH_REMOVE_HIT_PX,
    GUI_ATTACH_REMOVE_MARGIN_PX,
    GUI_ATTACH_REMOVE_TIP,
    GUI_ATTACH_TILE_PX,
    GUI_ATTACH_TILE_RADIUS,
    GUI_PLAY_BADGE_PX,
    GUI_PLAY_MARK,
)
from agent_project.gui.background import run_in_background
from agent_project.gui.motion import hover_fade, hover_level
from agent_project.gui.stroke import STROKE_WIDTH, StrokedFrame, stroke_rounded
from agent_project.gui.theme import TOKENS, qt_color
from agent_project.video_tool import poster_file, write_poster


class AttachTile(StrokedFrame):
    removed = Signal(str)
    opened = Signal(str)

    def __init__(
        self, virtual: str, host: Path | None, *, removable: bool = True
    ) -> None:
        super().__init__()
        self._virtual = virtual
        self._removable = removable
        self.setObjectName("attach-tile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(Path(virtual).name or virtual)
        if removable:
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(GUI_ATTACH_TILE_PX, GUI_ATTACH_TILE_PX)
        hover_fade(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        preview = QLabel()
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setObjectName("attach-ext")
        preview.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._preview = preview
        self._host = host
        self._play = QLabel(GUI_PLAY_MARK, self)
        self._play.setObjectName("play-glyph")
        self._play.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._play.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._show_face()
        layout.addWidget(preview)

    def stroke_radius(self) -> float:
        return float(GUI_ATTACH_TILE_RADIUS)

    def _show_face(self) -> None:
        host = self._host
        video = host is not None and is_video_path(host)
        self._play.setVisible(video)
        self._place_play()
        if video:
            poster = poster_file(host)
            if poster.is_file():
                self._preview.setPixmap(_tile_pixmap(poster))
                return
            self._preview.setText(_extension_label(self._virtual, host))
            run_in_background(lambda: write_poster(host), self._poster_ready)
            return
        thumb = _tile_pixmap(host) if host is not None else QPixmap()
        if thumb.isNull():
            self._preview.setText(_extension_label(self._virtual, host))
            return
        self._preview.setPixmap(thumb)

    def _place_play(self) -> None:
        badge = GUI_PLAY_BADGE_PX
        left = (self.width() - badge) // 2
        top = (self.height() - badge) // 2
        self._play.setGeometry(left, top, badge, badge)
        self._play.raise_()

    def _poster_ready(self, result: object, error: str) -> None:
        from PySide6.shiboken6 import isValid

        if not isValid(self) or error or not isinstance(result, Path):
            return
        self._preview.setPixmap(_tile_pixmap(result))
        self._play.raise_()

    def remove_visible(self) -> bool:
        """The round [x] shows on hover and while the tile has focus."""
        if not self._removable:
            return False
        return hover_level(self) > 0 or self.hasFocus()

    def remove_hit_rect(self) -> QRectF:
        half = GUI_ATTACH_REMOVE_HIT_PX / 2
        center = self._remove_circle().center()
        return QRectF(center.x() - half, center.y() - half, 2 * half, 2 * half)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        level = hover_level(self)
        if level > 0:
            shade = qt_color(GUI_ATTACH_HOVER_SHADE)
            shade.setAlphaF(shade.alphaF() * level)
            clip = QPainterPath()
            radius = float(GUI_ATTACH_TILE_RADIUS)
            clip.addRoundedRect(QRectF(self.rect()), radius, radius)
            painter.fillPath(clip, shade)
        if self.remove_visible():
            self._paint_remove(painter)
        painter.end()

    def event(self, event: QEvent) -> bool:
        if event.type() != QEvent.Type.ToolTip or not self._removable:
            return super().event(event)
        if self.remove_hit_rect().contains(QPointF(event.pos())):
            QToolTip.showText(event.globalPos(), GUI_ATTACH_REMOVE_TIP, self)
            return True
        return super().event(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        event.accept()
        if self._removable and self.remove_hit_rect().contains(event.position()):
            self.removed.emit(self._virtual)
            return
        self.opened.emit(self._virtual)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        keys = (Qt.Key.Key_Delete, Qt.Key.Key_Backspace)
        if self._removable and event.key() in keys:
            self.removed.emit(self._virtual)
            event.accept()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().focusOutEvent(event)
        self.update()

    def _remove_circle(self) -> QRectF:
        size = GUI_ATTACH_REMOVE_DIAMETER_PX
        left = self.width() - GUI_ATTACH_REMOVE_MARGIN_PX - size
        return QRectF(left, GUI_ATTACH_REMOVE_MARGIN_PX, size, size)

    def _paint_remove(self, painter: QPainter) -> None:
        circle = self._remove_circle()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qt_color(GUI_ATTACH_REMOVE_FILL))
        painter.drawEllipse(circle)
        stroke_rounded(painter, circle, circle.width() / 2, TOKENS.chrome_stroke)
        painter.setPen(QPen(qt_color(TOKENS.text_primary), STROKE_WIDTH))
        reach = GUI_ATTACH_REMOVE_GLYPH_PX
        center = circle.center()
        painter.drawLine(
            center + QPointF(-reach, -reach), center + QPointF(reach, reach)
        )
        painter.drawLine(
            center + QPointF(-reach, reach), center + QPointF(reach, -reach)
        )


class AttachStrip(QWidget):
    removed = Signal(str)
    opened = Signal(str)

    def __init__(self, *, removable: bool = True) -> None:
        super().__init__()
        self.setObjectName("attach-strip")
        self._removable = removable
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(8)
        self.hide()

    def set_items(self, items: list[tuple[str, Path | None]]) -> None:
        while self._row.count():
            item = self._row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for virtual, host in items:
            tile = AttachTile(virtual, host, removable=self._removable)
            tile.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            tile.removed.connect(self.removed)
            tile.opened.connect(self.opened)
            self._row.addWidget(tile)
        self._row.addStretch(1)
        self.setVisible(bool(items))


def _extension_label(virtual: str, host: Path | None) -> str:
    suffix = ""
    if host is not None:
        suffix = host.suffix
    if not suffix:
        suffix = Path(virtual).suffix
    label = suffix.lstrip(".").upper() or "FILE"
    return label[:6]


def _tile_pixmap(host: Path) -> QPixmap:
    if not is_image_path(host):
        return QPixmap()
    source = QPixmap(str(host))
    if source.isNull():
        return QPixmap()
    size = GUI_ATTACH_TILE_PX
    scaled = source.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = max(0, (scaled.width() - size) // 2)
    y = max(0, (scaled.height() - size) // 2)
    cropped = scaled.copy(x, y, size, size)
    rounded = QPixmap(size, size)
    rounded.fill(Qt.GlobalColor.transparent)
    painter = QPainter(rounded)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    radius = GUI_ATTACH_TILE_RADIUS
    path.addRoundedRect(0, 0, size, size, radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, cropped)
    painter.end()
    return rounded
