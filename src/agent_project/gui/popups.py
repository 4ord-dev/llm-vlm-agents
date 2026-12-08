"""Glass popups: menus and tooltips drawn as rounded translucent cards.

Qt's own tooltip and menu windows are square. These clear the window and paint
a rounded card themselves, so the corners show the glass behind.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, Qt
from PySide6.QtGui import QPainter, QPaintEvent, QShowEvent
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QMenu, QWidget
from shiboken6 import isValid

from agent_project.gui.motion import fade_window
from agent_project.gui.theme import TOKENS, qt_color


def paint_card(widget: QWidget) -> None:
    """Fill the widget with a rounded menu-coloured card and a hairline edge."""
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    painter.fillRect(widget.rect(), Qt.GlobalColor.transparent)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    inset = TOKENS.layout.popup_margin / 2
    rect = QRectF(widget.rect()).adjusted(inset, inset, -inset, -inset)
    painter.setBrush(qt_color(TOKENS.menu_fill))
    painter.setPen(qt_color(TOKENS.glass_stroke))
    painter.drawRoundedRect(rect, TOKENS.radii.control, TOKENS.radii.control)
    painter.end()


class GlassMenu(QMenu):
    """A QMenu with rounded translucent corners."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        super().showEvent(event)
        fade_window(self)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        paint_card(self)
        super().paintEvent(event)


class GlassCombo(QComboBox):
    """A combo box whose dropdown is a rounded translucent card like GlassMenu."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        popup = self.view().window()
        popup.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        popup.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def showPopup(self) -> None:  # noqa: N802 - Qt naming
        super().showPopup()
        fade_window(self.view().window())


class GlassToolTip(QLabel):
    """The tooltip card. One instance is shared by the whole app."""

    def __init__(self) -> None:
        super().__init__(
            None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
        )
        self.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setWordWrap(True)
        margin = TOKENS.layout.popup_margin + TOKENS.spacing.sm
        self.setContentsMargins(margin, margin // 2 + 2, margin, margin // 2 + 2)
        self.setMaximumWidth(TOKENS.layout.tooltip_max_width)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        paint_card(self)
        super().paintEvent(event)

    def show_text(self, text: str, global_pos: QPoint) -> None:
        self.setText(text)
        self.adjustSize()
        self.move(global_pos + QPoint(0, TOKENS.layout.tooltip_offset))
        was_hidden = not self.isVisible()
        self.show()
        self.raise_()
        if was_hidden:
            fade_window(self)


class TooltipFilter(QObject):
    """App-wide filter: shows widget tooltips in the glass card, not Qt's own."""

    _HIDE_EVENTS = frozenset(
        {
            QEvent.Type.Leave,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.KeyPress,
            QEvent.Type.Wheel,
            QEvent.Type.WindowDeactivate,
            QEvent.Type.Hide,
        }
    )

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.tip = GlassToolTip()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if not isValid(self.tip):
            return False
        kind = event.type()
        if kind == QEvent.Type.ToolTip and isinstance(watched, QWidget):
            text = watched.toolTip()
            if not text:
                self.tip.hide()
                return False
            self.tip.show_text(text, event.globalPos())
            return True
        if kind in self._HIDE_EVENTS and self.tip.isVisible():
            self.tip.hide()
        return False


def install_tooltips(app: QApplication) -> TooltipFilter:
    """Route every widget tooltip through the glass card."""
    tooltips = TooltipFilter(app)
    app.installEventFilter(tooltips)
    app.aboutToQuit.connect(lambda: app.removeEventFilter(tooltips))
    return tooltips
