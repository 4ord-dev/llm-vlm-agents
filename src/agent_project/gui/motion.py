"""Short, honest animations. Every helper jumps to its end state when still.

"Still" means the global switch is off (tests) or Reduce motion is on (the
Settings toggle, or macOS Reduce Motion). Animations are children of the
widget they move and delete themselves when they stop. Never animate a blur
effect or native glass, and keep opacity effects off large scroll areas.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import shiboken6
from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QRect,
    Qt,
    QVariantAnimation,
)
from PySide6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect, QWidget

from agent_project.consts import GUI_PRESS_PULSE_MS, GUI_PULSES_PROPERTY
from agent_project.gui.theme import TOKENS

QWIDGETSIZE_MAX = 16777215
HOVER_PROPERTY = "hoverLevel"
SLIDE_WIDTH_PROPERTY = "slideWidth"
_HALF = 0.5
OPACITY_KEY = "opacity"
HOVER_KEY = "hover"
_live: dict[tuple[int, str], QVariantAnimation] = {}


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


def _stop_previous(owner: QObject, key: str) -> None:
    """Stop the animation this owner last started under `key`, if still alive."""
    previous = _live.pop((id(owner), key), None)
    if previous is not None and shiboken6.isValid(previous):
        previous.stop()


def animate(
    owner: QObject,
    start: float,
    end: float,
    setter: Callable[[float], None],
    milliseconds: int,
    on_done: Callable[[], None] | None = None,
    key: str | None = None,
) -> QVariantAnimation | None:
    """Run setter(start..end). Still: set the end value and finish at once.

    With `key`, a running animation of the same owner and key is stopped first.
    """
    if key is not None:
        _stop_previous(owner, key)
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
    if key is not None:
        slot = (id(owner), key)
        _live[slot] = animation
        animation.finished.connect(lambda: _live.pop(slot, None))
    animation.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
    return animation


def _with_opacity(widget: QWidget) -> QGraphicsOpacityEffect:
    """A fresh effect; whatever animation drove the old one is stopped first."""
    _stop_previous(widget, OPACITY_KEY)
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    return effect


def _opacity_setter(effect: QGraphicsOpacityEffect) -> Callable[[float], None]:
    def set_opacity(value: float) -> None:
        if shiboken6.isValid(effect):
            effect.setOpacity(value)

    return set_opacity


def _clear_effect(widget: QWidget) -> None:
    if shiboken6.isValid(widget):
        widget.setGraphicsEffect(None)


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
        _opacity_setter(effect),
        milliseconds or TOKENS.motion.base,
        lambda: _clear_effect(widget),
        OPACITY_KEY,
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
        _clear_effect(widget)
        if hide:
            widget.hide()

    animate(
        widget,
        1.0,
        0.0,
        _opacity_setter(effect),
        milliseconds or TOKENS.motion.base,
        finish,
        OPACITY_KEY,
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


def pulse_count(button: QAbstractButton) -> int:
    """How many press pulses this button has started."""
    return int(button.property(GUI_PULSES_PROPERTY) or 0)


def press(button: QAbstractButton) -> None:
    """A brief dim on press, then back to full."""
    button.setProperty(GUI_PULSES_PROPERTY, pulse_count(button) + 1)
    if is_still():
        return
    effect = _with_opacity(button)
    dip = 1 - TOKENS.motion.press_opacity

    def step(value: float) -> None:
        if shiboken6.isValid(effect):
            effect.setOpacity(1 - dip * math.sin(math.pi * value))

    animate(
        button,
        0.0,
        1.0,
        step,
        GUI_PRESS_PULSE_MS,
        lambda: _clear_effect(button),
        OPACITY_KEY,
    )


class PressPulse(QObject):
    """Application-wide filter: every button dips briefly when it is pressed."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.MouseButtonPress:
            return False
        if isinstance(watched, QAbstractButton) and watched.isEnabled():
            try:
                press(watched)
            except RuntimeError:
                return False
        return False


_pulse_filter: list[PressPulse] = []


def install_press_pulse(app: QObject) -> None:
    """Install the filter once per process."""
    if _pulse_filter:
        return
    _pulse_filter.append(PressPulse(app))
    app.installEventFilter(_pulse_filter[0])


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


RESET_EVENTS = (
    QEvent.Type.Leave,
    QEvent.Type.Hide,
    QEvent.Type.WindowDeactivate,
    QEvent.Type.EnabledChange,
)


class HoverFade(QObject):
    """Animates a 0..1 `hoverLevel` property on enter and leave; widgets paint it.

    It holds no animation: `animate` tracks the running one by key, so a deleted
    C++ animation can never be touched. The filter never raises.
    """

    def __init__(self, widget: QWidget) -> None:
        super().__init__(widget)
        self._widget = widget
        widget.setProperty(HOVER_PROPERTY, 0.0)
        widget.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        widget.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        kind = event.type()
        if kind == QEvent.Type.Enter and self._widget.isEnabled():
            self._safely(1.0)
        elif kind in RESET_EVENTS:
            self._safely(0.0)
        return False

    def _safely(self, target: float) -> None:
        try:
            self._go(target)
        except RuntimeError:
            self._widget.setProperty(HOVER_PROPERTY, target)
        except AttributeError:
            return  # the widget is being destroyed

    def _go(self, target: float) -> None:
        current = hover_level(self._widget)

        def setter(value: float) -> None:
            self._widget.setProperty(HOVER_PROPERTY, value)
            self._widget.update()

        animate(
            self._widget, current, target, setter, TOKENS.motion.fast, key=HOVER_KEY
        )


def hover_fade(widget: QWidget) -> HoverFade:
    """Make `widget` track hover with an animated level (see hover_level)."""
    return HoverFade(widget)


def hover_level(widget: QWidget) -> float:
    return float(widget.property(HOVER_PROPERTY) or 0.0)
