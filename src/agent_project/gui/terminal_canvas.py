"""Paint a Textual screen as a character grid. No text box, no SVG."""

from __future__ import annotations

import math
from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from agent_project.consts import (
    GUI_INTERACTIVE_COLS,
    GUI_INTERACTIVE_FONT_POINTS,
    GUI_INTERACTIVE_ROWS,
    GUI_TERMINAL_BG,
    GUI_TERMINAL_FG,
)

Rgb = tuple[int, int, int]
Run = tuple[str, Rgb | None, Rgb | None, int]
Frame = tuple[tuple[Run, ...], ...]

_BOLD = 1
_ITALIC = 2
_UNDERLINE = 4
_REVERSE = 8
_MONO_FAMILIES = ["Menlo", "Consolas", "DejaVu Sans Mono", "monospace"]


def frame_strips(app: Any) -> Frame:
    """Rows of (text, fg, bg, flags) runs from the app's compositor.

    This uses Textual's compositor, the same source `App.export_screenshot`
    reads. Callers catch failures, so a Textual change cannot crash the window.
    """
    strips = app.screen._compositor.render_strips()
    return tuple(tuple(_run(segment) for segment in strip) for strip in strips)


def _run(segment: Any) -> Run:
    style = segment.style
    if style is None:
        return (segment.text, None, None, 0)
    flags = 0
    if style.bold:
        flags |= _BOLD
    if style.italic:
        flags |= _ITALIC
    if style.underline:
        flags |= _UNDERLINE
    if style.reverse:
        flags |= _REVERSE
    return (segment.text, _rgb(style.color), _rgb(style.bgcolor), flags)


def _rgb(color: Any) -> Rgb | None:
    if color is None or color.is_default:
        return None
    triplet = color.get_truecolor()
    return (triplet.red, triplet.green, triplet.blue)


class TerminalCanvas(QWidget):
    """A fixed-size grid of cells. Size depends on the font, never on the frame."""

    def __init__(self) -> None:
        super().__init__()
        font = QFont()
        font.setFamilies(_MONO_FAMILIES)
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(GUI_INTERACTIVE_FONT_POINTS)
        self.setFont(font)
        metrics = QFontMetricsF(font)
        self._cell_w = math.ceil(metrics.horizontalAdvance("M"))
        self._cell_h = math.ceil(metrics.height())
        self._ascent = metrics.ascent()
        self._frame: Frame = ()
        self._message = ""
        self.setFixedSize(self.sizeHint())
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    @property
    def cell_size(self) -> tuple[int, int]:
        return self._cell_w, self._cell_h

    @property
    def frame(self) -> Frame:
        return self._frame

    @property
    def message(self) -> str:
        return self._message

    def has_frame(self) -> bool:
        return bool(self._frame)

    def sizeHint(self) -> QSize:
        return QSize(
            GUI_INTERACTIVE_COLS * self._cell_w, GUI_INTERACTIVE_ROWS * self._cell_h
        )

    def set_frame(self, frame: Frame) -> None:
        if frame == self._frame:
            return
        self._frame = frame
        self.update()

    def set_message(self, text: str) -> None:
        self._message = text
        self.update()

    def cell_at(self, x: float, y: float) -> tuple[int, int]:
        col = min(max(int(x // self._cell_w), 0), GUI_INTERACTIVE_COLS - 1)
        row = min(max(int(y // self._cell_h), 0), GUI_INTERACTIVE_ROWS - 1)
        return col, row

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(GUI_TERMINAL_BG))
        if self._message:
            painter.setPen(QColor(GUI_TERMINAL_FG))
            painter.drawText(QPointF(self._cell_w, self._ascent), self._message)
            return
        for row, runs in enumerate(self._frame[:GUI_INTERACTIVE_ROWS]):
            self._paint_row(painter, row, runs)

    def _paint_row(self, painter: QPainter, row: int, runs: tuple[Run, ...]) -> None:
        col = 0
        top = row * self._cell_h
        for text, fg, bg, flags in runs:
            fore = QColor(*fg) if fg else QColor(GUI_TERMINAL_FG)
            back = QColor(*bg) if bg else QColor(GUI_TERMINAL_BG)
            if flags & _REVERSE:
                fore, back = back, fore
            width = len(text) * self._cell_w
            painter.fillRect(QRectF(col * self._cell_w, top, width, self._cell_h), back)
            font = QFont(self.font())
            font.setBold(bool(flags & _BOLD))
            font.setItalic(bool(flags & _ITALIC))
            font.setUnderline(bool(flags & _UNDERLINE))
            painter.setFont(font)
            painter.setPen(fore)
            for offset, char in enumerate(text):
                if char == " ":
                    continue
                painter.drawText(
                    QPointF((col + offset) * self._cell_w, top + self._ascent), char
                )
            col += len(text)
