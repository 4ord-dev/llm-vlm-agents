"""A painted bar chart of tokens per bucket: axis, grid, bars, hover tooltip."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from agent_project.consts import (
    USAGE_AXIS_PAD_PX,
    USAGE_BAR_ALPHA,
    USAGE_BAR_GAP_FRACTION,
    USAGE_BAR_RADIUS,
    USAGE_CHART_MIN_HEIGHT,
    USAGE_CHART_TICKS,
    USAGE_EMPTY_HINT,
    USAGE_HOVER_ALPHA,
    USAGE_LABEL_MIN_PX,
    USAGE_LABEL_PAD_PX,
)
from agent_project.gui.theme import TOKENS, qt_color
from agent_project.usage_stats import Bucket, nice_ceiling

THOUSAND = 1_000
MILLION = 1_000_000


def format_tokens(value: int) -> str:
    """1234567 -> 1.2M, 12345 -> 12.3k, 999 -> 999."""
    if value >= MILLION:
        return f"{value / MILLION:.1f}M"
    if value >= THOUSAND:
        return f"{value / THOUSAND:.1f}k"
    return str(value)


class UsageChart(QWidget):
    """Bars for the recent buckets, drawn with QPainter (no chart library)."""

    def __init__(self) -> None:
        super().__init__()
        self._buckets: list[Bucket] = []
        self._hovered = -1
        self.setMinimumHeight(USAGE_CHART_MIN_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMouseTracking(True)

    def buckets(self) -> list[Bucket]:
        return list(self._buckets)

    def set_buckets(self, buckets: list[Bucket]) -> None:
        self._buckets = list(buckets)
        self._hovered = -1
        self.update()

    def is_empty(self) -> bool:
        return not any(item.calls for item in self._buckets)

    def _plot_rect(self) -> QRectF:
        metrics = QFontMetrics(self.font())
        top = USAGE_AXIS_PAD_PX
        bottom = self.height() - metrics.height() - USAGE_LABEL_PAD_PX
        axis = (
            metrics.horizontalAdvance(format_tokens(self._ceiling()))
            + USAGE_AXIS_PAD_PX
        )
        return QRectF(axis, top, self.width() - axis - USAGE_AXIS_PAD_PX, bottom - top)

    def _ceiling(self) -> int:
        return nice_ceiling(max((item.tokens for item in self._buckets), default=0))

    def _bar_rect(self, plot: QRectF, index: int, tokens: int, ceiling: int) -> QRectF:
        slot = plot.width() / max(len(self._buckets), 1)
        gap = slot * USAGE_BAR_GAP_FRACTION
        height = plot.height() * tokens / ceiling
        return QRectF(
            plot.left() + slot * index + gap / 2,
            plot.bottom() - height,
            slot - gap,
            height,
        )

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot = self._plot_rect()
        ceiling = self._ceiling()
        self._paint_grid(painter, plot, ceiling)
        self._paint_bars(painter, plot, ceiling)
        self._paint_labels(painter, plot)
        if self.is_empty():
            painter.setPen(qt_color(TOKENS.text_secondary))
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, USAGE_EMPTY_HINT)
        painter.end()

    def _paint_grid(self, painter: QPainter, plot: QRectF, ceiling: int) -> None:
        metrics = painter.fontMetrics()
        for tick in range(USAGE_CHART_TICKS + 1):
            value = ceiling * tick // USAGE_CHART_TICKS
            y = plot.bottom() - plot.height() * tick / USAGE_CHART_TICKS
            painter.setPen(qt_color(TOKENS.glass_stroke_soft))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(qt_color(TOKENS.text_secondary))
            text = format_tokens(value)
            painter.drawText(
                QPointF(
                    plot.left() - USAGE_AXIS_PAD_PX - metrics.horizontalAdvance(text),
                    y + metrics.ascent() / 2,
                ),
                text,
            )

    def _paint_bars(self, painter: QPainter, plot: QRectF, ceiling: int) -> None:
        for index, item in enumerate(self._buckets):
            rect = self._bar_rect(plot, index, item.tokens, ceiling)
            if rect.height() <= 0:
                continue
            color = QColor(*TOKENS.accent)
            color.setAlpha(
                USAGE_HOVER_ALPHA if index == self._hovered else USAGE_BAR_ALPHA
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawPath(_rounded_top(rect, USAGE_BAR_RADIUS))

    def _paint_labels(self, painter: QPainter, plot: QRectF) -> None:
        slot = plot.width() / max(len(self._buckets), 1)
        step = max(1, math.ceil(USAGE_LABEL_MIN_PX / slot))
        painter.setPen(qt_color(TOKENS.text_secondary))
        for index, item in enumerate(self._buckets):
            if index % step:
                continue
            cell = QRectF(
                plot.left() + slot * index,
                plot.bottom(),
                slot * step,
                self.height() - plot.bottom(),
            )
            painter.drawText(
                cell,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                item.label,
            )

    def _index_at(self, x: float) -> int:
        plot = self._plot_rect()
        if not self._buckets or not plot.left() <= x <= plot.right():
            return -1
        slot = plot.width() / len(self._buckets)
        return int((x - plot.left()) // slot)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        index = self._index_at(event.position().x())
        if index != self._hovered:
            self._hovered = index
            self.update()
        if index < 0:
            QToolTip.hideText()
            return
        item = self._buckets[index]
        QToolTip.showText(
            event.globalPosition().toPoint(),
            f"{item.title}: {item.tokens:,} tokens \u00b7 {item.calls} calls",
            self,
        )

    def leaveEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        self._hovered = -1
        self.update()


def _rounded_top(rect: QRectF, radius: float) -> QPainterPath:
    radius = min(radius, rect.width() / 2, rect.height())
    path = QPainterPath()
    path.moveTo(rect.left(), rect.bottom())
    path.lineTo(rect.left(), rect.top() + radius)
    path.quadTo(rect.left(), rect.top(), rect.left() + radius, rect.top())
    path.lineTo(rect.right() - radius, rect.top())
    path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + radius)
    path.lineTo(rect.right(), rect.bottom())
    path.closeSubpath()
    return path
