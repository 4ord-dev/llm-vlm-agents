"""A Qt-side backdrop blur: glass that blurs the view scrolling under it.

Native glass sits below Qt's content view and can only blur the desktop. This
renders the part of the shown view (chat, file, Usage) that lies under a glass
surface, blurs it, caches it, and rebuilds at most once per event-loop turn.
The window points it at the view that is on show with `set_source`.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QEvent,
    QObject,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QRegion,
)
from PySide6.QtWidgets import QAbstractScrollArea, QScrollBar, QWidget

from agent_project.consts import (
    BACKDROP_CONTENT_DEBOUNCE_MS,
    BACKDROP_SCROLL_SETTLE_MS,
    BACKDROP_SCROLL_THROTTLE_MS,
)
from agent_project.gui import paint_debug
from agent_project.gui.shadow import soften
from agent_project.gui.stroke import STROKE_WIDTH, stroke_rounded
from agent_project.gui.theme import TOKENS, Rgba, qt_color

# What changes the picture under the glass; a plain repaint does not.
CONTENT_EVENTS = frozenset(
    {QEvent.Type.Resize, QEvent.Type.LayoutRequest, QEvent.Type.ChildAdded}
)
_state = {"builds": 0, "strong_builds": 0}


def builds() -> int:
    """How many rebuild passes ran (one per frame at most); tests watch this."""
    return _state["builds"]


def strong_builds() -> int:
    """How many strong (focus) blurs were built; tests watch this."""
    return _state["strong_builds"]


class _Slot:
    def __init__(
        self, rect_of: Callable[[], QRectF], downscale: int, passes: int
    ) -> None:
        self.rect_of = rect_of
        self.downscale = downscale
        self.passes = passes
        self.pixmap: QPixmap | None = None
        self.key: tuple | None = None
        self.lazy = False
        self.wanted = False


class BackdropBlur(QObject):
    """Blurred copies of the transcript region under each registered widget."""

    def __init__(self, source: QWidget) -> None:
        super().__init__(source)
        self._source: QWidget = source
        self._viewport: QWidget = source
        self._slots: dict[QWidget, _Slot] = {}
        self._strong: dict[QWidget, _Slot] = {}
        self._pending = False
        self._rendering = False
        self._held = False
        self._dirty = False
        self._version = 0
        self._scroll_dirty = False
        self._bars: list[QScrollBar] = []
        self._watched: set[QWidget] = set()
        self._throttle = QTimer(self)
        self._throttle.setSingleShot(True)
        self._throttle.setInterval(BACKDROP_SCROLL_THROTTLE_MS)
        self._throttle.timeout.connect(self._throttle_elapsed)
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(BACKDROP_SCROLL_SETTLE_MS)
        self._settle.timeout.connect(self._scroll_settled)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(BACKDROP_CONTENT_DEBOUNCE_MS)
        self._debounce.timeout.connect(self.invalidate)
        self.solid_of: Callable[[], bool] = lambda: False
        self.ready_of: Callable[[], bool] = lambda: True
        self.set_source(source)

    def source(self) -> QWidget:
        """The view the glass is blurring right now."""
        return self._source

    def set_source(self, source: QWidget) -> None:
        """Blur `source` from now on. A scroll area is followed by its own bars."""
        for bar in self._bars:
            bar.valueChanged.disconnect(self.scrolled)
            bar.rangeChanged.disconnect(self.invalidate)
        for widget in self._watched:
            widget.removeEventFilter(self)
        self._source = source
        scrolling = isinstance(source, QAbstractScrollArea)
        self._viewport = source.viewport() if scrolling else source
        self._bars = [source.verticalScrollBar()] if scrolling else []
        for bar in self._bars:
            bar.valueChanged.connect(self.scrolled)
            bar.rangeChanged.connect(self.invalidate)
        self._watched = {self._viewport}
        content = source.widget() if hasattr(source, "widget") else None
        if content is not None:
            self._watched.add(content)
        for widget in self._watched:
            widget.installEventFilter(self)
        self.invalidate()

    def register(
        self,
        target: QWidget,
        rect_of: Callable[[], QRectF],
        downscale: int | None = None,
        passes: int | None = None,
    ) -> None:
        """Blur what lies under `rect_of()` (target coordinates)."""
        if paint_debug.no_backdrop():
            return
        glass = TOKENS.glass
        self._slots[target] = _Slot(
            rect_of,
            glass.backdrop_downscale if downscale is None else downscale,
            glass.backdrop_passes if passes is None else passes,
        )
        self.invalidate()

    def register_strong(
        self,
        target: QWidget,
        rect_of: Callable[[], QRectF],
        downscale: int,
        passes: int,
    ) -> None:
        """A second, heavier blur of the same region; built only while wanted."""
        if paint_debug.no_backdrop():
            return
        slot = _Slot(rect_of, downscale, passes)
        slot.lazy = True
        self._strong[target] = slot

    def set_strong_wanted(self, target: QWidget, wanted: bool) -> None:
        """Build (or stop building) the strong blur of `target`."""
        slot = self._strong.get(target)
        if slot is None or slot.wanted == wanted:
            return
        slot.wanted = wanted
        if wanted:
            self.invalidate()

    def strong_pixmap(self, target: QWidget) -> QPixmap | None:
        slot = self._strong.get(target)
        return None if slot is None else slot.pixmap

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if (
            watched in self._watched
            and not self._rendering
            and event.type() in CONTENT_EVENTS
        ):
            self.invalidate()
        return False

    def scrolled(self, *_args) -> None:
        """While the shown view moves, rebuild at most once per throttle tick."""
        self._settle.start()
        if self._throttle.isActive():
            self._scroll_dirty = True
            return
        self.invalidate()
        self._throttle.start()

    def _throttle_elapsed(self) -> None:
        if not self._scroll_dirty:
            return
        self._scroll_dirty = False
        self.invalidate()
        self._throttle.start()

    def _scroll_settled(self) -> None:
        """No movement for a moment: the final position gets its exact blur."""
        if not self._scroll_dirty:
            return
        self._scroll_dirty = False
        self.invalidate()

    def touch(self) -> None:
        """The picture behind may have changed: rebuild once typing or layout pauses."""
        self._debounce.start()

    def hold(self, held: bool) -> None:
        """While held, changes only mark the blurs dirty; releasing rebuilds once."""
        self._held = held
        if not held and self._dirty:
            self._dirty = False
            self.invalidate()

    def invalidate(self, *_args) -> None:
        """Content or scroll changed: rebuild once, after the current events."""
        if self._held:
            self._dirty = True
            return
        self._version += 1
        if self._pending:
            return
        self._pending = True
        QTimer.singleShot(0, self, self._rebuild)

    def pixmap(self, target: QWidget) -> QPixmap | None:
        """The cached blur for `target`; a stale one is kept until the rebuild."""
        slot = self._slots.get(target)
        if slot is None:
            return None
        if slot.key is None or slot.key[:4] != self._geometry_key(target, slot):
            self.invalidate()
        return slot.pixmap

    def _geometry_key(self, target: QWidget, slot: _Slot) -> tuple:
        rect = slot.rect_of()
        origin = self._origin(target, rect)
        return (
            origin.x(),
            origin.y(),
            rect.size().toSize().toTuple(),
            target.devicePixelRatioF(),
        )

    def _origin(self, target: QWidget, rect: QRectF) -> QPoint:
        """Where `rect` starts inside the source viewport."""
        window = target.window()
        in_window = target.mapTo(window, rect.topLeft().toPoint())
        return in_window - self._viewport.mapTo(window, QPoint(0, 0))

    def _rebuild(self) -> None:
        self._pending = False
        if self._held:
            self._dirty = True
            return
        if not self.ready_of():
            return
        _state["builds"] += 1
        paint_debug.log(f"backdrop rebuild #{_state['builds']}", caller=True)
        for target, slot in (*self._slots.items(), *self._strong.items()):
            if not target.isVisible() or (slot.lazy and not slot.wanted):
                continue
            self._build(target, slot)
            target.update()

    def _build(self, target: QWidget, slot: _Slot) -> None:
        """Rebuild one slot: render the live viewport, then blur it."""
        rect = slot.rect_of()
        ratio = target.devicePixelRatioF()
        pad = slot.downscale * slot.passes
        size = rect.size().toSize()
        origin = self._origin(target, rect)
        padded = QRect(origin - QPoint(pad, pad), size + QSize(2 * pad, 2 * pad))
        image = QImage(
            round(padded.width() * ratio),
            round(padded.height() * ratio),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        image.setDevicePixelRatio(ratio)
        image.fill(
            qt_color(TOKENS.solid_bg) if self.solid_of() else Qt.GlobalColor.transparent
        )
        self._rendering = True
        try:
            self._viewport.render(
                image,
                QPoint(0, 0),
                QRegion(padded),
                QWidget.RenderFlag.DrawChildren | QWidget.RenderFlag.IgnoreMask,
            )
        finally:
            self._rendering = False
        image.setDevicePixelRatio(1.0)
        if slot.lazy:
            _state["strong_builds"] += 1
        blurred = soften(image, slot.downscale, slot.passes)
        crop = QRect(
            round(pad * ratio),
            round(pad * ratio),
            round(size.width() * ratio),
            round(size.height() * ratio),
        )
        slot.pixmap = QPixmap.fromImage(blurred.copy(crop))
        slot.pixmap.setDevicePixelRatio(ratio)
        slot.key = (*self._geometry_key(target, slot), self._version)


def paint_glass(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    blurred: QPixmap | None,
    stroke: tuple[int, int, int, int],
    tint: Rgba | None = None,
    strong: QPixmap | None = None,
    strong_opacity: float = 0.0,
) -> None:
    """Blur clipped to the rounded rect, a light tint that fades down, a stroke.

    `strong` is a heavier blur laid over the normal one at `strong_opacity`.
    """
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    painter.save()
    painter.setClipPath(path)
    if blurred is not None:
        painter.drawPixmap(rect.topLeft(), blurred)
    if strong is not None and strong_opacity > 0:
        painter.setOpacity(strong_opacity)
        painter.drawPixmap(rect.topLeft(), strong)
        painter.setOpacity(1.0)
    painter.fillPath(path, _tint(rect, tint))
    painter.restore()
    half = STROKE_WIDTH / 2
    stroke_rounded(
        painter,
        rect.adjusted(-half, -half, half, half),
        radius,
        stroke,
        STROKE_WIDTH,
    )


def _tint(rect: QRectF, tint: Rgba | None = None) -> QLinearGradient:
    """The tint (light by default), a little denser at the top, lighter below."""
    red, green, blue, alpha = TOKENS.glass_tint if tint is None else tint
    spread = TOKENS.glass.tint_gradient_alpha
    gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    gradient.setColorAt(0.0, QColor(red, green, blue, min(alpha + spread, 255)))
    gradient.setColorAt(1.0, QColor(red, green, blue, max(alpha - spread, 0)))
    return gradient
