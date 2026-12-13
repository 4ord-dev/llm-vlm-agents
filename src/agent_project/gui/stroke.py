"""One rounded stroke. Translucent QSS borders overlap at the joins and leave dots."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFrame,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabBar,
    QTabWidget,
    QTextEdit,
    QWidget,
)

from agent_project.consts import GUI_BT_CARD_RADIUS
from agent_project.gui.theme import TOKENS, pill_radius, qt_color

STROKE_WIDTH = 1.0
DOT_DELTA = 12
_INK = 12
_INK_RATIO = 0.9
_RING_SAMPLES = 4

# Object names whose QSS border is transparent on purpose.
_NO_STROKE = frozenset(
    {
        "activity-header",
        "attach-ext",
        "bt-row",
        "bubble-body",
        "bubble-title",
        "composer-button",
        "composer-input",
        "hint",
        "hover-action",
        "menu-row",
        "mode-hint",
        "send",
        "system-line",
    }
)

_FRAME_COLOR = {
    "attach-tile": "glass_stroke",
    "bt-card": "glass_stroke_soft",
    "bubble-error": "danger_stroke",
    "bubble-in": "glass_stroke_soft",
    "bubble-out": "bubble_user_stroke",
    "file-card": "glass_stroke_soft",
    "grant-card": "glass_stroke_soft",
    "interactive-message": "glass_stroke_soft",
    "print-card": "glass_stroke_soft",
    "why-card": "glass_stroke",
}

_FRAME_RADIUS = {
    "attach-tile": TOKENS.radii.tile,
    "bt-card": GUI_BT_CARD_RADIUS,
    "bubble-error": TOKENS.radii.bubble,
    "bubble-in": TOKENS.radii.bubble,
    "bubble-out": TOKENS.radii.bubble,
    "file-card": GUI_BT_CARD_RADIUS,
    "grant-card": GUI_BT_CARD_RADIUS,
    "interactive-message": TOKENS.radii.bubble,
    "print-card": GUI_BT_CARD_RADIUS,
    "why-card": TOKENS.radii.bubble,
}


def stroke_rounded(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    colour: QColor | tuple[int, int, int, int],
    width: float = STROKE_WIDTH,
) -> QPainterPath:
    """Inset by half the width and draw that path once. Returns the path."""
    path = rounded_stroke_path(rect, radius, width)
    color = colour if isinstance(colour, QColor) else qt_color(colour)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(color, width))
    painter.drawPath(path)
    painter.restore()
    return path


def rounded_stroke_path(
    rect: QRectF, radius: float, width: float = STROKE_WIDTH
) -> QPainterPath:
    """The single centerline: the rect inset by half the pen, one rounded path."""
    half = width / 2
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect).adjusted(half, half, -half, -half), radius, radius)
    return path


class StrokedFrame(QFrame):
    """A frame whose outline is `stroke_rounded`, not a style-sheet border."""

    def stroke_color(self) -> tuple[int, int, int, int]:
        return TOKENS.glass_stroke

    def stroke_radius(self) -> float:
        return float(TOKENS.radii.tile)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        painter = QPainter(self)
        stroke_rounded(
            painter,
            QRectF(self.rect()),
            self.stroke_radius(),
            self.stroke_color(),
        )
        painter.end()


class StrokeFilter(QObject):
    """Paints the shared stroke after the style has filled a QSS box."""

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt naming
        if event.type() != QEvent.Type.Paint or not isinstance(watched, QWidget):
            return False
        spec = _spec_for(watched)
        if spec is None or getattr(watched, "_stroke_guard", False):
            return False
        watched._stroke_guard = True
        try:
            watched.event(event)
            painter = QPainter(watched)
            stroke_rounded(painter, QRectF(watched.rect()), spec[0], spec[1])
            painter.end()
        finally:
            watched._stroke_guard = False
        return True


def install_stroke_filter() -> None:
    """Install the filter once on the running application."""
    app = QApplication.instance()
    if app is None or app.findChildren(StrokeFilter):
        return
    app.installEventFilter(StrokeFilter(app))


def join_excess(image: QImage) -> int:
    """How many levels the brightest rim pixel sits above that side's median."""
    return max(_edge_excess(image, axis) for axis in range(_RING_SAMPLES))


def _edge_excess(image: QImage, axis: int) -> int:
    horizontal = axis < 2
    length = image.width() if horizontal else image.height()
    limit = image.height() if horizontal else image.width()
    if length < 3 or limit < 1:
        return 0
    forward = axis % 2 == 0
    center = length // 2
    row = _first_ink(image, center, limit, horizontal, forward)
    if row < 0:
        return 0
    center_luma = _at(image, center, row, horizontal)
    floor = round(center_luma * _INK_RATIO)
    samples = [
        _at(image, index, row, horizontal)
        for index in range(length)
        if _at(image, index, row, horizontal) >= floor
    ]
    if not samples:
        return 0
    samples.sort()
    return max(samples) - samples[len(samples) // 2]


def _first_ink(
    image: QImage, center: int, limit: int, horizontal: bool, forward: bool
) -> int:
    indexes = range(limit) if forward else range(limit - 1, -1, -1)
    for index in indexes:
        if _at(image, center, index, horizontal) >= _INK:
            return index
    return -1


def _at(image: QImage, along: int, across: int, horizontal: bool) -> int:
    x, y = (along, across) if horizontal else (across, along)
    color = image.pixelColor(x, y)
    return max(color.red(), color.green(), color.blue())


def _spec_for(widget: QWidget) -> tuple[float, tuple[int, int, int, int]] | None:
    from agent_project.gui.glass_pill import GlassPill
    from agent_project.gui.mode_hint import ModeHint
    from agent_project.gui.panels import GlassPanel

    if isinstance(widget, (GlassPanel, GlassPill, ModeHint, StrokedFrame)):
        return None
    name = widget.objectName()
    if name in _NO_STROKE or "border: none" in widget.styleSheet():
        return None
    if name == "icon-button":
        if not isinstance(widget, QPushButton) or not widget.isChecked():
            return None
        radius = pill_radius(TOKENS.layout.rail_button)
        return _clamped(widget, radius), TOKENS.glass_stroke
    named = _named_spec(widget, name)
    if named is not None:
        return named
    if widget.property("cellStyle"):
        return _clamped(widget, TOKENS.spacing.xs), TOKENS.glass_stroke_soft
    if isinstance(widget, QPushButton):
        return _clamped(widget, TOKENS.radii.control), TOKENS.glass_stroke
    if isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit)):
        if _inside_spinner(widget):
            return None
        radius = (
            pill_radius(TOKENS.layout.pill_height)
            if name == "search"
            else TOKENS.radii.control + TOKENS.spacing.xs // 2
        )
        color = TOKENS.glass_stroke_soft if name == "code" else TOKENS.glass_stroke
        return _clamped(widget, radius), color
    if isinstance(widget, (QComboBox, QSpinBox)):
        return _clamped(widget, TOKENS.radii.control), TOKENS.glass_stroke
    if isinstance(widget, QAbstractItemView):
        if name != "card-list" and not widget.windowFlags() & Qt.WindowType.Popup:
            return None
        color = TOKENS.glass_stroke_soft if name == "card-list" else TOKENS.glass_stroke
        return _clamped(widget, TOKENS.radii.control - TOKENS.spacing.xs), color
    parent = widget.parentWidget()
    if isinstance(parent, QTabWidget) and not isinstance(widget, QTabBar):
        return _clamped(widget, TOKENS.radii.control), TOKENS.glass_stroke_soft
    return None


def _named_spec(
    widget: QWidget, name: str
) -> tuple[float, tuple[int, int, int, int]] | None:
    if name == "pill":
        radius = pill_radius(TOKENS.layout.pill_height)
        return _clamped(widget, radius), TOKENS.chrome_stroke
    if name == "cite":
        radius = pill_radius(TOKENS.layout.tag_height)
        return _clamped(widget, radius), TOKENS.glass_stroke_soft
    if name == "suggestion":
        radius = pill_radius(TOKENS.layout.chip_height)
        return _clamped(widget, radius), TOKENS.glass_stroke
    if name == "toast":
        return (
            _clamped(widget, TOKENS.radii.control + TOKENS.spacing.xs // 2),
            TOKENS.glass_stroke,
        )
    if name in _FRAME_COLOR:
        color = getattr(TOKENS, _FRAME_COLOR[name])
        return _clamped(widget, _FRAME_RADIUS[name]), color
    return None


def _clamped(widget: QWidget, radius: int) -> float:
    return float(min(radius, widget.width() // 2, widget.height() // 2))


def _inside_spinner(widget: QWidget) -> bool:
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, (QComboBox, QSpinBox)):
            return True
        parent = parent.parentWidget()
    return False
