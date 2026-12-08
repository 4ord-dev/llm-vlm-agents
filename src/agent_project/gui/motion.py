"""Short, honest animations. Every helper jumps to its end state when still.

"Still" means the global switch is off (tests) or Reduce motion is on (the
Settings toggle, or macOS Reduce Motion). Animations are children of the
widget they move and delete themselves when they stop. Never animate a blur
effect or native glass, and keep opacity effects off large scroll areas.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QRect,
    Qt,
    QVariantAnimation,
)
from PySide6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect, QWidget

from agent_project.gui.theme import TOKENS

QWIDGETSIZE_MAX = 16777215
HOVER_PROPERTY = "hoverLevel"
SLIDE_WIDTH_PROPERTY = "slideWidth"
_HALF = 0.5


class _State:
    enabled = True
    reduce = False


def set_enabled(enabled: bool) -> None:
    """Global kill switch: tests turn motion off here."""
    _State.enabled = enabled


def set_reduce_motion(reduce: bool) -> None:
    """The owner's Reduce motion choice (Settings or macOS)."""
    _State.reduce = reduce


def is_still() -> bool:
    return not _State.enabled or _State.reduce


def duration(milliseconds: int) -> int:
    """The real duration: zero when motion is off."""
    return 0 if is_still() else milliseconds


def _curve() -> QEasingCurve:
    return QEasingCurve(getattr(QEasingCurve.Type, TOKENS.motion.easing))


def animate(
    owner: QObject,
    start: float,
    end: float,
    setter: Callable[[float], None],
    milliseconds: int,
    on_done: Callable[[], None] | None = None,
) -> QVariantAnimation | None:
    """Run setter(start..end). Still: set the end value and finish at once."""
    if duration(milliseconds) == 0:
        setter(end)
        if on_done is not None:
            on_done()
        return None
    animation = QVariantAnimation(owner)
    animation.setStartValue(float(start))
    animation.setEndValue(float(end))
    animation.setDuration(milliseconds)
    animation.setEasingCurve(_curve())
    animation.valueChanged.connect(lambda value: setter(float(value)))
    if on_done is not None:
        animation.finished.connect(on_done)
    animation.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
    return animation


def _with_opacity(widget: QWidget) -> QGraphicsOpacityEffect:
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    return effect


def fade_in(widget: QWidget, milliseconds: int | None = None) -> None:
    """Show the widget and bring it from transparent to opaque."""
    widget.show()
    if is_still():
        return
    effect = _with_opacity(widget)
    effect.setOpacity(0.0)
    animate(
        widget,
        0.0,
        1.0,
        effect.setOpacity,
        milliseconds or TOKENS.motion.base,
        lambda: widget.setGraphicsEffect(None),
    )


def fade_out(
    widget: QWidget, hide: bool = True, milliseconds: int | None = None
) -> None:
    """Fade to transparent, then hide the widget (opacity is restored)."""
    if is_still():
        if hide:
            widget.hide()
        return
    effect = _with_opacity(widget)

    def finish() -> None:
        widget.setGraphicsEffect(None)
        if hide:
            widget.hide()

    animate(
        widget, 1.0, 0.0, effect.setOpacity, milliseconds or TOKENS.motion.base, finish
    )


def slide_panel(widget: QWidget, show: bool) -> None:
    """Open or close a side panel by animating its maximum width."""
    if show:
        target = int(widget.property(SLIDE_WIDTH_PROPERTY) or widget.sizeHint().width())
        widget.setMaximumWidth(0 if not is_still() else QWIDGETSIZE_MAX)
        widget.show()
        animate(
            widget,
            0,
            target,
            lambda value: widget.setMaximumWidth(round(value)),
            TOKENS.motion.base,
            lambda: widget.setMaximumWidth(QWIDGETSIZE_MAX),
        )
        return
    if widget.isVisible():
        widget.setProperty(SLIDE_WIDTH_PROPERTY, widget.width())

    def finish() -> None:
        widget.hide()
        widget.setMaximumWidth(QWIDGETSIZE_MAX)

    animate(
        widget,
        widget.width(),
        0,
        lambda value: widget.setMaximumWidth(round(value)),
        TOKENS.motion.base,
        finish,
    )


def pop(widget: QWidget) -> None:
    """Dialogs and menus: scale up from 0.96 while fading in."""
    if not widget.isWindow():
        fade_in(widget)
        return
    if is_still():
        return
    final = QRect(widget.geometry())
    scale = TOKENS.motion.pop_scale
    widget.setWindowOpacity(0.0)

    def step(value: float) -> None:
        widget.setWindowOpacity(value)
        grow = scale + (1 - scale) * value
        smaller = QRect(0, 0, round(final.width() * grow), round(final.height() * grow))
        smaller.moveCenter(final.center())
        widget.setGeometry(smaller)

    animate(
        widget, 0.0, 1.0, step, TOKENS.motion.base, lambda: widget.setGeometry(final)
    )


def fade_window(window: QWidget) -> None:
    """Popup windows (menus): fade the whole window in without moving it."""
    window.setWindowOpacity(1.0)
    if is_still():
        return
    window.setWindowOpacity(0.0)
    animate(window, 0.0, 1.0, window.setWindowOpacity, TOKENS.motion.fast)


def press(button: QAbstractButton) -> None:
    """A brief dim on press, then back to full."""
    if is_still():
        return
    effect = _with_opacity(button)
    dip = 1 - TOKENS.motion.press_opacity

    def step(value: float) -> None:
        effect.setOpacity(1 - dip * math.sin(math.pi * value))

    animate(
        button,
        0.0,
        1.0,
        step,
        TOKENS.motion.fast,
        lambda: button.setGraphicsEffect(None),
    )


def message_appear(row: QWidget) -> None:
    """Chat rows: fade in and rise by a few pixels."""
    row.show()
    layout = row.layout()
    if is_still() or layout is None:
        return
    margins = layout.contentsMargins()
    rise = TOKENS.motion.rise_px

    def lift(value: float) -> None:
        layout.setContentsMargins(
            margins.left(),
            round(margins.top() + value),
            margins.right(),
            margins.bottom(),
        )

    animate(
        row,
        rise,
        0,
        lift,
        TOKENS.motion.base,
        lambda: layout.setContentsMargins(margins),
    )
    fade_in(row)


class HoverFade(QObject):
    """Animates a 0..1 `hoverLevel` property on enter and leave; widgets paint it."""

    def __init__(self, widget: QWidget) -> None:
        super().__init__(widget)
        self._widget = widget
        widget.setProperty(HOVER_PROPERTY, 0.0)
        widget.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        widget.installEventFilter(self)
        self._animation: QVariantAnimation | None = None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        kind = event.type()
        if kind == QEvent.Type.Enter:
            self._go(1.0)
        elif kind in (QEvent.Type.Leave, QEvent.Type.Hide):
            self._go(0.0)
        return False

    def _go(self, target: float) -> None:
        if self._animation is not None:
            self._animation.stop()
        current = hover_level(self._widget)

        def setter(value: float) -> None:
            self._widget.setProperty(HOVER_PROPERTY, value)
            self._widget.update()

        self._animation = animate(
            self._widget, current, target, setter, TOKENS.motion.fast
        )


def hover_fade(widget: QWidget) -> HoverFade:
    """Make `widget` track hover with an animated level (see hover_level)."""
    return HoverFade(widget)


def hover_level(widget: QWidget) -> float:
    return float(widget.property(HOVER_PROPERTY) or 0.0)
