"""Rows for the Bluetooth page: a button row, an animated drawer, a grouped card."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from agent_project.bluetooth.state import BtDevice
from agent_project.consts import (
    GUI_BT_CARD_RADIUS,
    GUI_BT_DOT,
    GUI_BT_DRAWER_MS,
    GUI_BT_ROW_HEIGHT,
    GUI_BT_ROW_ICON,
    GUI_BT_SIGNAL_BAR_GAP,
    GUI_BT_SIGNAL_BAR_MIN,
    GUI_BT_SIGNAL_BAR_STEP,
    GUI_BT_SIGNAL_BAR_WIDTH,
    GUI_BT_SIGNAL_BARS,
)
from agent_project.gui.icons import icon_pixmap
from agent_project.gui.motion import animate, hover_fade, hover_level
from agent_project.gui.theme import TOKENS, qt_color

_PERCENT = 100
_OFF_OPACITY = 0.35
_BAR_ROUNDING = 1
_DRAWER_KEY = "bt-drawer"
_ICON_BY_MINOR = (
    ("head", "headphones"),
    ("phone", "phone"),
    ("printer", "printer"),
    ("watch", "watch"),
)
_GENERIC_ICON = "bluetooth"


def corner_path(rect: QRectF, radius: float, top: bool, bottom: bool) -> QPainterPath:
    """A rectangle whose top and/or bottom corners are rounded, the rest square."""
    path = QPainterPath()
    top_radius = radius if top else 0.0
    bottom_radius = radius if bottom else 0.0
    path.moveTo(rect.left() + top_radius, rect.top())
    path.lineTo(rect.right() - top_radius, rect.top())
    if top:
        path.arcTo(
            QRectF(rect.right() - 2 * radius, rect.top(), 2 * radius, 2 * radius),
            90,
            -90,
        )
    path.lineTo(rect.right(), rect.bottom() - bottom_radius)
    if bottom:
        path.arcTo(
            QRectF(
                rect.right() - 2 * radius,
                rect.bottom() - 2 * radius,
                2 * radius,
                2 * radius,
            ),
            0,
            -90,
        )
    path.lineTo(rect.left() + bottom_radius, rect.bottom())
    if bottom:
        path.arcTo(
            QRectF(rect.left(), rect.bottom() - 2 * radius, 2 * radius, 2 * radius),
            270,
            -90,
        )
    path.lineTo(rect.left(), rect.top() + top_radius)
    if top:
        path.arcTo(QRectF(rect.left(), rect.top(), 2 * radius, 2 * radius), 180, -90)
    path.closeSubpath()
    return path


def icon_name(minor_type: str) -> str:
    """The row icon for a profiler minor type such as Headset or Mobile Phone."""
    lowered = minor_type.lower()
    for word, name in _ICON_BY_MINOR:
        if word in lowered:
            return name
    return _GENERIC_ICON


def signal_bars(percent: int | None) -> int:
    """0..GUI_BT_SIGNAL_BARS lit bars for a 0-100 signal strength."""
    if not percent:
        return 0
    step = _PERCENT / GUI_BT_SIGNAL_BARS
    return min(GUI_BT_SIGNAL_BARS, max(1, -int(-percent // step)))


class SignalGlyph(QWidget):
    """Four painted bars, as in the menu bar. No text, ever."""

    def __init__(self, bars: int) -> None:
        super().__init__()
        self._bars = bars
        height = GUI_BT_SIGNAL_BAR_MIN + GUI_BT_SIGNAL_BAR_STEP * (
            GUI_BT_SIGNAL_BARS - 1
        )
        width = GUI_BT_SIGNAL_BARS * (GUI_BT_SIGNAL_BAR_WIDTH + GUI_BT_SIGNAL_BAR_GAP)
        self.setFixedSize(width, height)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def lit(self) -> int:
        return self._bars

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(GUI_BT_SIGNAL_BARS):
            bar = GUI_BT_SIGNAL_BAR_MIN + GUI_BT_SIGNAL_BAR_STEP * index
            on = index < self._bars
            painter.setBrush(qt_color(TOKENS.text_primary if on else TOKENS.text_muted))
            painter.setOpacity(1.0 if on else _OFF_OPACITY)
            left = index * (GUI_BT_SIGNAL_BAR_WIDTH + GUI_BT_SIGNAL_BAR_GAP)
            painter.drawRoundedRect(
                QRectF(left, self.height() - bar, GUI_BT_SIGNAL_BAR_WIDTH, bar),
                _BAR_ROUNDING,
                _BAR_ROUNDING,
            )
        painter.end()


class DeviceRow(QPushButton):
    """The whole row is one button: hover fill, press pulse, opens the drawer."""

    def __init__(
        self,
        name: str,
        secondary: str,
        icon: str,
        bars: int | None,
        connected: bool = False,
    ) -> None:
        super().__init__()
        self.setObjectName("bt-row")
        self.corners = (False, False)
        self._below: QWidget | None = None
        self.setProperty("connected", connected)
        self.setFixedHeight(GUI_BT_ROW_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        hover_fade(self)
        layout = QHBoxLayout(self)
        margin = TOKENS.spacing.md
        layout.setContentsMargins(margin, 0, margin, 0)
        layout.setSpacing(margin)
        mark = QLabel()
        mark.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        mark.setPixmap(icon_pixmap(icon, TOKENS.text_primary, GUI_BT_ROW_ICON))
        layout.addWidget(mark)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        self.name_label = QLabel(name)
        self.name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.detail_label = QLabel(secondary)
        self.detail_label.setObjectName("hint")
        self.detail_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        texts.addStretch(1)
        texts.addWidget(self.name_label)
        texts.addWidget(self.detail_label)
        texts.addStretch(1)
        layout.addLayout(texts, 1)
        self.glyph: SignalGlyph | None = None
        if connected:
            layout.addWidget(_Dot())
        elif bars is not None:
            self.glyph = SignalGlyph(bars)
            layout.addWidget(self.glyph)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        return QSize(0, GUI_BT_ROW_HEIGHT)

    def set_corners(self, top: bool, bottom: bool, below: QWidget | None) -> None:
        """Which card corners this row touches; `below` is its drawer, if any."""
        self.corners = (top, bottom)
        self._below = below
        self.update()

    def _path(self) -> QPainterPath:
        top, bottom = self.corners
        covered = self._below is not None and self._below.height() > 0
        rect = QRectF(self.rect())
        return corner_path(rect, GUI_BT_CARD_RADIUS - 1, top, bottom and not covered)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        level = hover_level(self)
        connected = bool(self.property("connected"))
        if level > 0 or connected:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = self._path()
            if connected:
                painter.fillPath(path, qt_color(TOKENS.selection))
            fill = QColor(qt_color(TOKENS.hover_fill))
            fill.setAlpha(round(fill.alpha() * level))
            painter.fillPath(path, fill)
            painter.end()
        super().paintEvent(event)


class _Dot(QWidget):
    """The accent dot of a connected row."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(GUI_BT_DOT, GUI_BT_DOT)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qt_color(TOKENS.accent))
        painter.drawEllipse(self.rect())
        painter.end()


class Drawer(QWidget):
    """Height 0 -> content, animated; holds action buttons and an optional note."""

    moved = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("bt-drawer")
        self._open = False
        self._level = 0.0
        self.setMaximumHeight(0)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._body = QVBoxLayout(self)
        margin = TOKENS.spacing.md
        self._body.setContentsMargins(margin, 0, margin, margin)
        self._body.setSpacing(TOKENS.spacing.sm)
        self._actions = QHBoxLayout()
        self._actions.setSpacing(TOKENS.spacing.sm)
        self._body.addLayout(self._actions)
        self.buttons: dict[str, QPushButton] = {}
        self.note = QLabel()
        self.note.setObjectName("hint")
        self.note.setWordWrap(True)
        self.note.hide()
        self._body.addWidget(self.note)

    def add_action(self, key: str, label: str) -> QPushButton:
        button = QPushButton(label)
        self.buttons[key] = button
        self._actions.addWidget(button)
        return button

    def finish_actions(self) -> None:
        self._actions.addStretch(1)

    def show_note(self, text: str) -> None:
        self.note.setText(text)
        self.note.setVisible(bool(text))
        if self._open:
            self._animate_to(1.0)

    def is_open(self) -> bool:
        return self._open

    def full_height(self) -> int:
        return self.sizeHint().height()

    def open(self) -> None:
        self._open = True
        self._animate_to(1.0)

    def close_drawer(self) -> None:
        self._open = False
        self._animate_to(0.0)

    def _animate_to(self, target: float) -> None:
        animate(
            self,
            self._level,
            target,
            self._set_level,
            GUI_BT_DRAWER_MS,
            key=_DRAWER_KEY,
        )

    def _set_level(self, level: float) -> None:
        self._level = level
        self.setMaximumHeight(round(self.full_height() * level))
        self.updateGeometry()
        self.moved.emit()


class DeviceEntry(QWidget):
    """One row with its drawer. `toggled` tells the panel to close the others."""

    toggled = Signal(object)

    def __init__(self, row: DeviceRow, drawer: Drawer, key: str = "") -> None:
        super().__init__()
        self.key = key
        self.row = row
        self.drawer = drawer
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(row)
        layout.addWidget(drawer)
        row.clicked.connect(self._clicked)
        drawer.moved.connect(row.update)

    def set_corners(self, top: bool, bottom: bool) -> None:
        """Tell the row which corners of the card it sits in."""
        self.row.set_corners(top, bottom, self.drawer)

    def _clicked(self) -> None:
        if self.drawer.is_open():
            self.drawer.close_drawer()
            return
        self.toggled.emit(self)
        self.drawer.open()


class GroupCard(QWidget):
    """A section heading above one rounded card; hairlines between entries."""

    def __init__(self, title: str, entries: list[DeviceEntry]) -> None:
        super().__init__()
        self.title = title
        self.entries = entries
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TOKENS.spacing.sm)
        heading = QLabel(title)
        heading.setObjectName("section-title")
        layout.addWidget(heading)
        card = QFrame()
        card.setObjectName("bt-card")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(0)
        for index, entry in enumerate(entries):
            if index:
                inner.addWidget(_separator())
            inner.addWidget(entry)
            entry.set_corners(index == 0, index == len(entries) - 1)
        layout.addWidget(card)


def _separator() -> QFrame:
    line = QFrame()
    line.setObjectName("bt-sep")
    line.setFixedHeight(1)
    return line


def device_secondary(device: BtDevice, state: str) -> str:
    """Kind and state, such as 'Headset · connected · linked to Agentic'."""
    parts = [device.minor_type, state]
    return " \u00b7 ".join(part for part in parts if part)
