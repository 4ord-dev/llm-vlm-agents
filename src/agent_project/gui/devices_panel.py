"""The Devices side panel: known devices, Discover, pairing, quick actions, log."""

from __future__ import annotations

import sys
from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    GUI_ADD_BY_ADDRESS_LABEL,
    GUI_ADD_BY_ADDRESS_PROMPT,
    GUI_ADD_BY_ADDRESS_TITLE,
    GUI_DEVICE_ERROR,
    GUI_DEVICE_NEVER_SEEN,
    GUI_DEVICE_OFFLINE,
    GUI_DEVICE_ONLINE,
    GUI_DEVICES_EMPTY_BODY,
    GUI_DEVICES_EMPTY_TITLE,
    GUI_DEVICES_EXTRA_MISSING,
    GUI_DISCONNECT_LABEL,
    GUI_DISCOVER_LABEL,
    GUI_DISCOVER_NOTHING_MACOS,
    GUI_DISCOVERING_LABEL,
    GUI_MESSAGE_NOTIFY_TITLE,
    GUI_MESSAGE_PROMPT,
    GUI_MESSAGE_TITLE,
    GUI_PAIR_LABEL,
    GUI_PAIR_PROMPT,
    GUI_PAIR_TITLE,
    GUI_PING_LABEL,
    GUI_SEND_MESSAGE_LABEL,
    GUI_SIM_BADGE,
)
from agent_project.devices.constants import (
    CMD_NOTIFY,
    CMD_PING,
    DISCOVER_DEFAULT_S,
)
from agent_project.devices.hub import DeviceHub
from agent_project.devices.models import Device
from agent_project.gui.activity_bar import ActivityBar
from agent_project.gui.background import run_in_background
from agent_project.gui.companion_help import CompanionHelp
from agent_project.gui.flow_layout import FlowLayout
from agent_project.gui.theme import TOKENS

ACTIVITY_LINES = 6


def _wrapping(text: str, object_name: str = "") -> QLabel:
    label = QLabel(text)
    if object_name:
        label.setObjectName(object_name)
    label.setWordWrap(True)
    label.setMinimumWidth(0)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    return label


def _fit_width(card: QFrame) -> QFrame:
    """Follow the dock width. A long label wraps instead of widening the card."""
    card.setMinimumWidth(0)
    card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    return card


def _dot(online: bool) -> QLabel:
    dot = QLabel()
    dot.setFixedSize(TOKENS.layout.dot, TOKENS.layout.dot)
    dot.setObjectName("dot-on" if online else "dot-off")
    return dot


def status_text(device: Device) -> str:
    if device.online:
        return GUI_DEVICE_ONLINE
    if device.last_seen:
        return GUI_DEVICE_OFFLINE.format(seen=device.last_seen[:16].replace("T", " "))
    return GUI_DEVICE_NEVER_SEEN


class DevicesPanel(QWidget):
    """Talks to the hub only through background jobs; never blocks the window."""

    message = Signal(str)
    _line = Signal(str)

    def __init__(self, hub_provider: Callable[[], DeviceHub | None]) -> None:
        super().__init__()
        self._hub_provider = hub_provider
        self._hub: DeviceHub | None = None
        margin = TOKENS.spacing.md
        outer = QVBoxLayout(self)
        outer.setContentsMargins(margin, margin, margin, margin)
        outer.setSpacing(TOKENS.spacing.sm)
        top = QHBoxLayout()
        self.discover_button = QPushButton(GUI_DISCOVER_LABEL)
        self.discover_button.clicked.connect(self.discover)
        top.addWidget(self.discover_button)
        self.add_button = QPushButton(GUI_ADD_BY_ADDRESS_LABEL)
        self.add_button.clicked.connect(self.add_by_address)
        top.addWidget(self.add_button)
        top.addStretch(1)
        outer.addLayout(top)
        self.spinner = ActivityBar()
        outer.addWidget(self.spinner)
        self._notice = QLabel(GUI_DEVICES_EXTRA_MISSING)
        self._notice.setObjectName("hint")
        self._notice.setWordWrap(True)
        self._notice.hide()
        outer.addWidget(self._notice)
        self.nothing_hint = QLabel(GUI_DISCOVER_NOTHING_MACOS)
        self.nothing_hint.setObjectName("hint")
        self.nothing_hint.setWordWrap(True)
        self.nothing_hint.hide()
        outer.addWidget(self.nothing_hint)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(TOKENS.spacing.sm)
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(TOKENS.spacing.sm)
        column.addLayout(self._rows)
        self._empty = self._empty_state()
        column.addWidget(self._empty)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(self.fontMetrics().lineSpacing() * ACTIVITY_LINES)
        outer.addWidget(self.log)
        self._line.connect(self._add_line)

    # ---- state ------------------------------------------------------------

    def hub(self) -> DeviceHub | None:
        if self._hub is None:
            self._hub = self._hub_provider()
            if self._hub is not None:
                self._hub.add_listener(self._line.emit)
                for line in self._hub.activity():
                    self.log.appendPlainText(line)
        return self._hub

    def _empty_state(self) -> QWidget:
        card = _fit_width(QFrame())
        card.setObjectName("why-card")
        layout = QVBoxLayout(card)
        title = _wrapping(GUI_DEVICES_EMPTY_TITLE, "greeting-sub")
        body = QLabel(GUI_DEVICES_EMPTY_BODY)
        body.setWordWrap(True)
        self.help = CompanionHelp()
        layout.addWidget(title)
        layout.addWidget(body)
        layout.addWidget(self.help)
        return card

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        """Rebuild the device rows from the hub's registry."""
        hub = self.hub()
        self._notice.setVisible(hub is None)
        while self._rows.count():
            item = self._rows.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        devices = hub.list_devices() if hub else []
        self._empty.setVisible(hub is not None and not devices)
        self.discover_button.setEnabled(hub is not None)
        self.add_button.setEnabled(hub is not None)
        self.row_buttons: dict[str, dict[str, QPushButton]] = {}
        for device in devices:
            self._rows.addWidget(self._row(device))
        self._rows.addStretch(1)

    def _row(self, device: Device) -> QWidget:
        card = _fit_width(QFrame())
        card.setObjectName("why-card")
        layout = QVBoxLayout(card)
        head = QHBoxLayout()
        badge = f"  [{GUI_SIM_BADGE}]" if device.simulated else ""
        head.addWidget(_dot(device.online))
        head.addWidget(_wrapping(device.name + badge), 1)
        layout.addLayout(head)
        state = _wrapping(status_text(device), "hint")
        layout.addWidget(state)
        buttons: dict[str, QPushButton] = {}
        actions = FlowLayout(spacing=TOKENS.spacing.sm)
        if device.paired:
            wanted = (
                ("ping", GUI_PING_LABEL, self.ping),
                ("message", GUI_SEND_MESSAGE_LABEL, self.send_message),
                ("disconnect", GUI_DISCONNECT_LABEL, self.disconnect),
            )
        else:
            wanted = (("pair", GUI_PAIR_LABEL, self.pair),)
        for key, label, handler in wanted:
            button = QPushButton(label)
            button.clicked.connect(lambda _c=False, run=handler: run(device))
            buttons[key] = button
            actions.addWidget(button)
        layout.addLayout(actions)
        self.row_buttons[device.id] = buttons
        return card

    # ---- actions ----------------------------------------------------------

    def _add_line(self, line: str) -> None:
        self.log.appendPlainText(line)
        if self.isVisible():
            self.refresh()

    def _run(self, work, after=None, with_result=None) -> None:
        def done(result, error: str) -> None:
            self.spinner.stop()
            self.discover_button.setText(GUI_DISCOVER_LABEL)
            if error:
                self.message.emit(GUI_DEVICE_ERROR.format(message=error))
            self.refresh()
            if with_result is not None and not error:
                with_result(result)
            if after is not None and not error:
                after()

        self.spinner.start()
        run_in_background(work, done)

    def discover(self) -> None:
        hub = self.hub()
        if hub is None:
            return
        self.discover_button.setText(GUI_DISCOVERING_LABEL)
        self.nothing_hint.hide()
        self._run(
            lambda: hub.discover(DISCOVER_DEFAULT_S), with_result=self._after_discover
        )

    def _after_discover(self, devices: list[Device]) -> None:
        """On macOS, finding nothing usually means Local Network is not allowed."""
        nothing = not any(device.online for device in devices)
        self.nothing_hint.setVisible(nothing and sys.platform == "darwin")

    def add_by_address(self) -> None:
        hub = self.hub()
        address, accepted = QInputDialog.getText(
            self, GUI_ADD_BY_ADDRESS_TITLE, GUI_ADD_BY_ADDRESS_PROMPT
        )
        if hub is None or not accepted or not address.strip():
            return
        self._run(lambda: hub.add_by_address(address))

    def pair(self, device: Device) -> None:
        hub = self.hub()
        code, accepted = QInputDialog.getText(
            self, GUI_PAIR_TITLE.format(name=device.name), GUI_PAIR_PROMPT
        )
        if hub is None or not accepted or not code.strip():
            return
        self._run(lambda: hub.pair(device.id, code))

    def ping(self, device: Device) -> None:
        hub = self.hub()
        if hub is not None:
            self._run(lambda: hub.send(device.id, CMD_PING, {}))

    def send_message(self, device: Device) -> None:
        hub = self.hub()
        text, accepted = QInputDialog.getText(
            self, GUI_MESSAGE_TITLE.format(name=device.name), GUI_MESSAGE_PROMPT
        )
        if hub is None or not accepted or not text.strip():
            return
        args = {"title": GUI_MESSAGE_NOTIFY_TITLE, "text": text}
        self._run(lambda: hub.send(device.id, CMD_NOTIFY, args))

    def disconnect(self, device: Device) -> None:
        hub = self.hub()
        if hub is not None:
            self._run(lambda: hub.disconnect(device.id))
