"""A raster picture in a zoomable box. A GIF plays; a broken file shows nothing."""

from __future__ import annotations

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, QSizeF
from PySide6.QtGui import QImageReader, QMovie, QPainter, QPixmap

from agent_project.gui.zoom_view import ZoomView


class ImageView(ZoomView):
    """`ok` is False when Qt cannot decode the bytes."""

    def __init__(self, data: bytes) -> None:
        super().__init__()
        self._pixmap = QPixmap()
        self._movie: QMovie | None = None
        self._bytes = QByteArray(data)
        self._buffer = QBuffer(self._bytes, self)
        self._buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        reader = QImageReader(self._buffer)
        reader.setAutoTransform(True)
        animated = reader.supportsAnimation() and reader.imageCount() != 1
        self._buffer.seek(0)
        if animated:
            self._start_movie()
            return
        self._pixmap = QPixmap.fromImage(reader.read())

    @property
    def ok(self) -> bool:
        if self._movie is not None:
            return self._movie.isValid()
        return not self._pixmap.isNull()

    def animated(self) -> bool:
        return self._movie is not None

    def _start_movie(self) -> None:
        movie = QMovie(self._buffer, QByteArray(), self)
        movie.jumpToFrame(0)
        movie.frameChanged.connect(self.update)
        self._movie = movie
        movie.start()

    def _frame(self) -> QPixmap:
        if self._movie is not None:
            return self._movie.currentPixmap()
        return self._pixmap

    def content_size(self) -> QSizeF:
        return QSizeF(self._frame().size())

    def paint_content(self, painter: QPainter, target: QRectF) -> None:
        painter.drawPixmap(target, self._frame(), QRectF(self._frame().rect()))
