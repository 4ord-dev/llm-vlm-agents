"""A transparent layer over the text box that plays a change.

The real text is hidden while it plays. The layer draws the new text itself in
strips, each strip sliding from where its text used to be, and draws the old
text that was removed as a ghost that rises and fades in red.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QWidget

from agent_project.gui.theme import TOKENS, qt_color
from agent_project.gui.viewer_consts import (
    LIVE_EXIT_MS,
    LIVE_FADE_MS,
    LIVE_SLIDE_MS,
    TAB_SPACES,
)


@dataclass(frozen=True)
class Ghost:
    """Old text that is going away, at its old place in the view."""

    rect: QRect
    text: str


@dataclass(frozen=True)
class Strip:
    """One piece of a line. It starts `(dx, dy)` away and slides home.

    `fresh` marks new text: it appears green once the old text has left.
    """

    x_start: int
    x_end: int
    top: int
    height: int
    dx: int
    dy: int
    fresh: bool


def tinted(picture: QPixmap, color: QColor) -> QPixmap:
    """The same glyphs, all in one colour."""
    result = QPixmap(picture)
    painter = QPainter(result)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(result.rect(), color)
    painter.end()
    return result


def total_ms(has_ghosts: bool) -> int:
    """How long the whole change plays: the exit first, then the slide and fade."""
    return exit_ms(has_ghosts) + max(LIVE_SLIDE_MS, LIVE_FADE_MS)


def exit_ms(has_ghosts: bool) -> int:
    return LIVE_EXIT_MS if has_ghosts else 0


class DiffOverlay(QWidget):
    """Paints one frame for a time in milliseconds since the change began."""

    def __init__(
        self,
        viewport: QWidget,
        picture: QPixmap,
        ghosts: list[Ghost],
        strips: list[Strip],
        font: QFont,
    ) -> None:
        super().__init__(viewport)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._picture = picture
        self._green = tinted(picture, qt_color(TOKENS.success))
        self._ghosts = ghosts
        self._strips = strips
        self._font = font
        self._exit = exit_ms(bool(ghosts))
        self._time = 0.0
        self.setGeometry(viewport.rect())

    def set_time(self, milliseconds: float) -> None:
        self._time = milliseconds
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        leaving = 1.0 if self._exit == 0 else min(1.0, self._time / self._exit)
        later = max(0.0, self._time - self._exit)
        slide = min(1.0, later / LIVE_SLIDE_MS)
        fade = min(1.0, later / LIVE_FADE_MS)
        if leaving < 1.0:
            self._paint_ghosts(painter, leaving)
        for strip in self._strips:
            if strip.fresh and leaving < 1.0:
                continue
            self._paint_strip(painter, strip, 1.0 - slide, fade)
        painter.end()

    def _paint_ghosts(self, painter: QPainter, leaving: float) -> None:
        color = qt_color(TOKENS.danger)
        color.setAlpha(round(color.alpha() * (1.0 - leaving)))
        painter.setFont(self._font)
        painter.setPen(color)
        rise = round(TOKENS.motion.rise_px * leaving)
        ascent = painter.fontMetrics().ascent()
        for ghost in self._ghosts:
            text = ghost.text.expandtabs(TAB_SPACES)
            painter.drawText(
                QPoint(ghost.rect.x(), ghost.rect.y() - rise + ascent), text
            )

    def _paint_strip(
        self, painter: QPainter, strip: Strip, away: float, fade: float
    ) -> None:
        ratio = self._picture.devicePixelRatio()
        width = strip.x_end - strip.x_start
        target = QRectF(
            strip.x_start + strip.dx * away,
            strip.top + strip.dy * away,
            width,
            strip.height,
        )
        source = QRectF(
            strip.x_start * ratio,
            strip.top * ratio,
            width * ratio,
            strip.height * ratio,
        )
        painter.drawPixmap(target, self._picture, source)
        if strip.fresh and fade < 1.0:
            painter.setOpacity(1.0 - fade)
            painter.drawPixmap(target, self._green, source)
            painter.setOpacity(1.0)
