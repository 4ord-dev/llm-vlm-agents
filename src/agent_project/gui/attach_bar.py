"""Clickable attachment tiles for the desktop composer."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from agent_project.attachments import is_image_path
from agent_project.consts import GUI_ATTACH_TILE_PX, GUI_ATTACH_TILE_RADIUS
from agent_project.gui.stroke import StrokedFrame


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
        if removable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip("Click to remove")
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(virtual)
        self.setFixedSize(GUI_ATTACH_TILE_PX, GUI_ATTACH_TILE_PX)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        preview = QLabel()
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setObjectName("attach-ext")
        thumb = _tile_pixmap(host) if host is not None else QPixmap()
        if not thumb.isNull():
            preview.setPixmap(thumb)
        else:
            preview.setText(_extension_label(virtual, host))
        layout.addWidget(preview)

    def stroke_radius(self) -> float:
        return float(GUI_ATTACH_TILE_RADIUS)

    def mousePressEvent(self, event) -> None:
        if self._removable and event.button() == Qt.MouseButton.LeftButton:
            self.removed.emit(self._virtual)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.opened.emit(self._virtual)
            event.accept()
            return
        super().mousePressEvent(event)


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
