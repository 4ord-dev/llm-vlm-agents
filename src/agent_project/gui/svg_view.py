"""An SVG drawn with QtSvg in a zoomable box, and a check that says where it fails."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QByteArray, QRectF, QSizeF, QXmlStreamReader
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgRenderer

from agent_project.gui.zoom_consts import SVG_FALLBACK_SIZE, SVG_NOT_DRAWABLE
from agent_project.gui.zoom_view import ZoomView

FIRST_LINE = 1


@dataclass(frozen=True)
class SvgProblem:
    """Why the source cannot be drawn. `line` counts from 1."""

    line: int
    message: str


def svg_problem(text: str) -> SvgProblem | None:
    """None when `text` is well-formed XML that QtSvg can draw."""
    reader = QXmlStreamReader(text)
    while not reader.atEnd():
        reader.readNext()
    if reader.hasError():
        return SvgProblem(int(reader.lineNumber()), reader.errorString())
    if not QSvgRenderer(QByteArray(text.encode("utf-8"))).isValid():
        return SvgProblem(FIRST_LINE, SVG_NOT_DRAWABLE)
    return None


class SvgView(ZoomView):
    """`load` swaps the source. A source that cannot be drawn keeps the last picture."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self._renderer: QSvgRenderer | None = None
        self.problem: SvgProblem | None = None
        self.load(text)

    def load(self, text: str) -> SvgProblem | None:
        """Draw `text`. A bad source keeps the last picture and returns the problem."""
        problem = svg_problem(text)
        self.problem = problem
        if problem is not None:
            return problem
        renderer = QSvgRenderer(QByteArray(text.encode("utf-8")), self)
        self._renderer = renderer
        self.update()
        return None

    def has_picture(self) -> bool:
        return self._renderer is not None

    def content_size(self) -> QSizeF:
        renderer = self._renderer
        if renderer is None:
            return QSizeF()
        size = QSizeF(renderer.defaultSize())
        if size.isEmpty():
            size = renderer.viewBoxF().size()
        if size.isEmpty():
            return QSizeF(*SVG_FALLBACK_SIZE)
        return size

    def paint_content(self, painter: QPainter, target: QRectF) -> None:
        if self._renderer is not None:
            self._renderer.render(painter, target)
