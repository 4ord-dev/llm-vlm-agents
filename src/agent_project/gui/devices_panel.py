"""The Devices side panel: known devices, Discover, pairing, quick actions, log."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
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

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    GUI_ADD_BY_ADDRESS_LABEL,
    GUI_ADD_BY_ADDRESS_PROMPT,
    GUI_ADD_BY_ADDRESS_TITLE,
    GUI_COMPANION_VERSION_UNKNOWN,
    GUI_COMPANION_VERSIONS,
    GUI_CONNECT_LABEL,
    GUI_DETAILS_HIDE_LABEL,
    GUI_DETAILS_LOCAL_TOOLS,
    GUI_DETAILS_MODE,
    GUI_DETAILS_MODE_TEXTS,
    GUI_DETAILS_MODE_UNKNOWN,
    GUI_DETAILS_NO_LOCAL_TOOLS,
    GUI_DETAILS_NO_PATHS,
    GUI_DETAILS_NO_PORTS,
    GUI_DETAILS_NO_TOOLS,
    GUI_DETAILS_PATHS,
    GUI_DETAILS_PORT_COMMAND,
    GUI_DETAILS_PORT_HEADER,
    GUI_DETAILS_PORTS,
    GUI_DETAILS_READ_ONLY,
    GUI_DETAILS_SHOW_LABEL,
    GUI_DETAILS_TOOLS,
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
    GUI_TOOLS_UPDATED,
    GUI_UPDATE_COMPANION_LABEL,
    GUI_UPDATE_GOAL,
    GUI_UPDATE_MANUAL_HINT,
    GUI_UPDATE_PROGRESS,
    GUI_UPDATE_RESULT_FIELD,
    GUI_UPDATE_SUBJECT,
    STATUS_OK,
)
from agent_project.devices.backends.base import BackendError
from agent_project.devices.companion_update import (
    MANUAL_UPDATE,
    bundled_version,
    push_update,
)
from agent_project.devices.constants import (
    CMD_LIST_PATHS,
    CMD_LIST_TOOLS,
    CMD_NOTIFY,
    CMD_PING,
    DISCOVER_DEFAULT_S,
    PING_TOOLS_MS,
    TOOLS_UPDATED,
    UPDATE_ACTION,
)
from agent_project.devices.hub import DeviceHub
from agent_project.devices.models import Device
from agent_project.devices.namespace import show_path
from agent_project.gui.activity_bar import ActivityBar
from agent_project.gui.background import run_in_background
from agent_project.gui.companion_help import CompanionHelp
from agent_project.gui.flow_layout import FlowLayout
from agent_project.gui.grant_card import GrantCard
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


def _fetch_details(hub: DeviceHub, device_id: str) -> dict:
    """Paths and local tools from the device. A device that refuses gives none."""
    info: dict = {}
    try:
        info["paths"] = list(hub.send(device_id, CMD_LIST_PATHS, {}).get("paths", []))
    except BackendError:
        pass
    try:
        info["local_tools"] = list(
            hub.send(device_id, CMD_LIST_TOOLS, {}).get("local_tools", [])
        )
    except BackendError:
        pass
    return info


def _command_parts(command: str | dict) -> tuple[str, str]:
    """(name, description) of a port command; a bare name has no description."""
    if isinstance(command, dict):
        return str(command.get("name", "")), str(command.get("description", ""))
    return str(command), ""


def _version_key(version: str) -> tuple[int, ...]:
    """Numbers of a version string; no digits sorts before every version."""
    return tuple(int(part) for part in re.findall(r"\d+", version))


def update_available(device: Device, bundled: str) -> bool:
    """The companion reports an older version than the bundled one."""
    return _version_key(device.companion_version) < _version_key(bundled)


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
        self._open: set[str] = set()
        self._info: dict[str, dict] = {}
        self._tools_note: dict[str, str] = {}
        self._update_note: dict[str, str] = {}
        self._update_gate = ConfirmationGate()
        self._grant_card: GrantCard | None = None
        self._ping_timer = QTimer(self)
        self._ping_timer.setInterval(PING_TOOLS_MS)
        self._ping_timer.timeout.connect(self._ping_online)
        self.detail_buttons: dict[str, QPushButton] = {}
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
        self._grant_slot = QVBoxLayout()
        outer.addLayout(self._grant_slot)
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
        if not self._ping_timer.isActive():
            self._ping_timer.start()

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
        self.detail_buttons = {}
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
        note = self._tools_note.get(device.id, "")
        if note:
            layout.addWidget(_wrapping(note, "hint"))
        buttons: dict[str, QPushButton] = {}
        if device.paired:
            self._add_version_lines(layout, device)
        actions = FlowLayout(spacing=TOKENS.spacing.sm)
        if device.paired:
            link = (
                ("disconnect", GUI_DISCONNECT_LABEL, self.disconnect)
                if device.online
                else ("connect", GUI_CONNECT_LABEL, self.connect)
            )
            wanted = (
                ("ping", GUI_PING_LABEL, self.ping),
                ("message", GUI_SEND_MESSAGE_LABEL, self.send_message),
                link,
            )
        else:
            wanted = (("pair", GUI_PAIR_LABEL, self.pair),)
        for key, label, handler in wanted:
            button = QPushButton(label)
            button.clicked.connect(lambda _c=False, run=handler: run(device))
            buttons[key] = button
            actions.addWidget(button)
        known = device.online or device.companion_version
        if device.paired and known and update_available(device, bundled_version()):
            buttons["update"] = self._update_button(device)
            actions.addWidget(buttons["update"])
        layout.addLayout(actions)
        self.row_buttons[device.id] = buttons
        if device.paired:
            layout.addWidget(self._details(device))
        return card

    def _add_version_lines(self, layout: QVBoxLayout, device: Device) -> None:
        """Companion and bundled versions, the manual hint and the update note."""
        bundled = bundled_version()
        version = device.companion_version or GUI_COMPANION_VERSION_UNKNOWN
        text = GUI_COMPANION_VERSIONS.format(version=version, bundled=bundled)
        layout.addWidget(_wrapping(text, "hint"))
        if device.online and not device.can_update:
            hint = _wrapping(GUI_UPDATE_MANUAL_HINT + MANUAL_UPDATE, "hint")
            layout.addWidget(hint)
        note = self._update_note.get(device.id, "")
        if note:
            layout.addWidget(_wrapping(note, "hint"))

    def _update_button(self, device: Device) -> QPushButton:
        button = QPushButton(GUI_UPDATE_COMPANION_LABEL)
        button.setEnabled(device.online and device.can_update)
        if not device.can_update:
            button.setToolTip(MANUAL_UPDATE)
        button.clicked.connect(lambda _c=False: self.update_companion(device))
        return button

    def _details(self, device: Device) -> QWidget:
        """A Details toggle and, when open, tools, mode, paths, local tools."""
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(TOKENS.spacing.sm)
        opened = device.id in self._open
        label = GUI_DETAILS_HIDE_LABEL if opened else GUI_DETAILS_SHOW_LABEL
        toggle = QPushButton(label)
        toggle.clicked.connect(lambda _c=False: self.toggle_details(device))
        self.detail_buttons[device.id] = toggle
        column.addWidget(toggle, 0, Qt.AlignmentFlag.AlignLeft)
        if opened:
            for line in self.detail_lines(device):
                column.addWidget(_wrapping(line, "hint"))
            self._add_ports(column, device)
        return holder

    def _add_ports(self, column: QVBoxLayout, device: Device) -> None:
        """The serial ports block, read from what connect stored on the device."""
        if not device.ports:
            column.addWidget(_wrapping(GUI_DETAILS_NO_PORTS, "hint"))
            return
        column.addWidget(_wrapping(GUI_DETAILS_PORTS, "hint"))
        for entry in device.ports:
            header = GUI_DETAILS_PORT_HEADER.format(
                port=entry.get("port", ""),
                board=entry.get("board_guess", ""),
                name=entry.get("name", ""),
            )
            column.addWidget(_wrapping(header, "hint"))
            for command in entry.get("commands", []):
                name, description = _command_parts(command)
                label = _wrapping(GUI_DETAILS_PORT_COMMAND.format(name=name), "hint")
                label.setToolTip(description)
                column.addWidget(label)

    def detail_lines(self, device: Device) -> list[str]:
        """The text of the details: one label per line."""
        tools = ", ".join(device.allowed_tools)
        lines = [
            GUI_DETAILS_TOOLS.format(tools=tools) if tools else GUI_DETAILS_NO_TOOLS
        ]
        mode = GUI_DETAILS_MODE_TEXTS.get(device.path_mode, GUI_DETAILS_MODE_UNKNOWN)
        lines.append(GUI_DETAILS_MODE.format(mode=mode))
        loaded = self._info.get(device.id, {})
        paths = loaded.get("paths", [])
        lines.append(GUI_DETAILS_PATHS if paths else GUI_DETAILS_NO_PATHS)
        for item in paths:
            mark = f" {GUI_DETAILS_READ_ONLY}" if item.get("read_only") else ""
            lines.append(f"  {show_path(device.id, str(item.get('path', '')))}{mark}")
        local = loaded.get("local_tools", [])
        lines.append(GUI_DETAILS_LOCAL_TOOLS if local else GUI_DETAILS_NO_LOCAL_TOOLS)
        for item in local:
            lines.append(f"  {item.get('name', '')}: {item.get('description', '')}")
        return lines

    def toggle_details(self, device: Device) -> None:
        if device.id in self._open:
            self._open.discard(device.id)
            self.refresh()
            return
        self._open.add(device.id)
        self.refresh()
        self._load_details(device)

    def _load_details(self, device: Device) -> None:
        hub = self.hub()
        if hub is None or not device.online:
            return
        self._run(
            lambda: _fetch_details(hub, device.id), with_result=self._store(device)
        )

    def _store(self, device: Device) -> Callable[[dict], None]:
        def keep(info: dict) -> None:
            self._info[device.id] = info
            self.refresh()

        return keep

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
        if hub is None:
            return

        def work() -> str:
            reply = hub.send(device.id, CMD_PING, {})
            return hub.sync_tools(device.id, reply)

        self._run(
            work,
            with_result=lambda status: self._note_updated(
                [device.id] if status == TOOLS_UPDATED else []
            ),
        )

    def _ping_online(self) -> None:
        """Ask each live device for its tools hash. A change reloads its tools."""
        hub = self.hub()
        if hub is None or not self.isVisible():
            return

        def work() -> list[str]:
            updated: list[str] = []
            for device in hub.list_devices():
                if not device.online or not device.paired:
                    continue
                try:
                    reply = hub.send(device.id, CMD_PING, {})
                    status = hub.sync_tools(device.id, reply)
                except BackendError:
                    continue
                if status == TOOLS_UPDATED:
                    updated.append(device.id)
            return updated

        run_in_background(work, self._quiet_note)

    def _quiet_note(self, result: object, error: str) -> None:
        if error or not isinstance(result, list):
            return
        self._note_updated([item for item in result if isinstance(item, str)])

    def _note_updated(self, device_ids: list[str]) -> None:
        if not device_ids:
            return
        for device_id in device_ids:
            self._tools_note[device_id] = GUI_TOOLS_UPDATED
        self.refresh()

    def send_message(self, device: Device) -> None:
        hub = self.hub()
        text, accepted = QInputDialog.getText(
            self, GUI_MESSAGE_TITLE.format(name=device.name), GUI_MESSAGE_PROMPT
        )
        if hub is None or not accepted or not text.strip():
            return
        args = {"title": GUI_MESSAGE_NOTIFY_TITLE, "text": text}
        self._run(lambda: hub.send(device.id, CMD_NOTIFY, args))

    def connect(self, device: Device) -> None:
        """Hello with the stored key; refresh tools, mode, paths and local tools."""
        hub = self.hub()
        if hub is None:
            return

        def work() -> dict:
            hub.connect(device.id)
            return _fetch_details(hub, device.id)

        self._run(work, with_result=self._store(device))

    def disconnect(self, device: Device) -> None:
        hub = self.hub()
        if hub is not None:
            self._run(lambda: hub.disconnect(device.id))

    def update_companion(self, device: Device) -> None:
        """Ask on a glass grant card; nothing is sent before Allow."""
        if self.hub() is None or not device.can_update:
            return
        if self._grant_card is not None:
            self._grant_card.block()
            self._grant_card.deleteLater()
        subject = GUI_UPDATE_SUBJECT.format(name=device.name)
        card = GrantCard(UPDATE_ACTION, subject, GUI_UPDATE_GOAL)
        card.decided.connect(lambda yes: self._update_decided(device, subject, yes))
        self._grant_card = card
        self._grant_slot.addWidget(card)

    def _update_decided(self, device: Device, subject: str, allowed: bool) -> None:
        hub = self.hub()
        if hub is None or not allowed:
            return
        self._update_gate.grant(UPDATE_ACTION, subject)
        self._update_note[device.id] = GUI_UPDATE_PROGRESS
        self.refresh()

        def keep(result, error: str) -> None:
            self.spinner.stop()
            text = error or json.loads(result.text).get(GUI_UPDATE_RESULT_FIELD, "")
            self._update_note[device.id] = text
            if not error and result.status != STATUS_OK:
                self.message.emit(GUI_DEVICE_ERROR.format(message=text))
            self.refresh()

        self.spinner.start()
        run_in_background(lambda: push_update(hub, device.id, self._update_gate), keep)
