"""The Devices side panel: known devices, Discover, pairing, quick actions, log."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    COMPANION_LAUNCH_COMMAND,
    GUI_COPY_LABEL,
    GUI_DEVICE_ERROR,
    GUI_DEVICE_NEVER_SEEN,
    GUI_DEVICE_OFFLINE,
    GUI_DEVICE_ONLINE,
    GUI_DEVICES_EMPTY_BODY,
    GUI_DEVICES_EMPTY_TITLE,
    GUI_DEVICES_EXTRA_MISSING,
    GUI_DISCONNECT_LABEL,
    GUI_DISCOVER_LABEL,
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
from agent_project.gui.flow_layout import FlowLayout
from agent_project.gui.theme import TOKENS

ACTIVITY_LINES = 6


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
        top.addStretch(1)
        outer.addLayout(top)
        self.spinner = ActivityBar()
        outer.addWidget(self.spinner)
        self._notice = QLabel(GUI_DEVICES_EXTRA_MISSING)
        self._notice.setObjectName("hint")
        self._notice.setWordWrap(True)
        self._notice.hide()
        outer.addWidget(self._notice)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(TOKENS.spacing.sm)
        holder = QWidget()
        holder.setLayout(self._rows)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)
        self._empty = self._empty_state()
        outer.addWidget(self._empty)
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
        card = QFrame()
        card.setObjectName("why-card")
        layout = QVBoxLayout(card)
        title = QLabel(GUI_DEVICES_EMPTY_TITLE)
        title.setObjectName("greeting-sub")
        body = QLabel(GUI_DEVICES_EMPTY_BODY)
        body.setWordWrap(True)
        self.command = QLineEdit(COMPANION_LAUNCH_COMMAND)
        self.command.setReadOnly(True)
        copy = QPushButton(GUI_COPY_LABEL)
        copy.clicked.connect(self._copy_command)
        layout.addWidget(title)
        layout.addWidget(body)
        layout.addWidget(self.command)
        layout.addWidget(copy, 0, Qt.AlignmentFlag.AlignLeft)
        return card

    def _copy_command(self) -> None:
        QApplication.clipboard().setText(COMPANION_LAUNCH_COMMAND)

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
        self.row_buttons: dict[str, dict[str, QPushButton]] = {}
        for device in devices:
            self._rows.addWidget(self._row(device))
        self._rows.addStretch(1)

    def _row(self, device: Device) -> QWidget:
        card = QFrame()
        card.setObjectName("why-card")
        layout = QVBoxLayout(card)
        head = QHBoxLayout()
        badge = f"  [{GUI_SIM_BADGE}]" if device.simulated else ""
        head.addWidget(_dot(device.online))
        head.addWidget(QLabel(device.name + badge), 1)
        layout.addLayout(head)
        state = QLabel(status_text(device))
        state.setObjectName("hint")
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

    def _run(self, work, after=None) -> None:
        def done(_result, error: str) -> None:
            self.spinner.stop()
            self.discover_button.setText(GUI_DISCOVER_LABEL)
            if error:
                self.message.emit(GUI_DEVICE_ERROR.format(message=error))
            self.refresh()
            if after is not None and not error:
                after()

        self.spinner.start()
        run_in_background(work, done)

    def discover(self) -> None:
        hub = self.hub()
        if hub is None:
            return
        self.discover_button.setText(GUI_DISCOVERING_LABEL)
        self._run(lambda: hub.discover(DISCOVER_DEFAULT_S))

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
