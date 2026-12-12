"""The Bluetooth side panel: Connected, Known and Nearby as grouped lists."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from agent_project.bluetooth.constants import (
    PAIR_NOTE,
    RSSI_CEILING,
    RSSI_FLOOR,
    SCAN_DEFAULT_S,
)
from agent_project.bluetooth.models import Service
from agent_project.bluetooth.service import BluetoothService
from agent_project.bluetooth.state import BtDevice, BtView
from agent_project.consts import (
    GUI_BT_CONNECT_LABEL,
    GUI_BT_CONNECTED,
    GUI_BT_CONNECTED_GROUP,
    GUI_BT_CONNECTED_STATE,
    GUI_BT_DETAIL_BATTERY,
    GUI_BT_DETAIL_KINDS,
    GUI_BT_DETAIL_SIGNAL,
    GUI_BT_DETAILS_LABEL,
    GUI_BT_DISCONNECT_LABEL,
    GUI_BT_ERROR,
    GUI_BT_FORGET_LABEL,
    GUI_BT_KNOWN_GROUP,
    GUI_BT_LINKED,
    GUI_BT_NEARBY_GROUP,
    GUI_BT_NONE,
    GUI_BT_NOT_CONNECTED_DETAILS,
    GUI_BT_SCAN_LABEL,
    GUI_BT_SETTINGS_NOTE,
    GUI_BT_SETTINGS_URL,
    GUI_BT_SIMULATED_LABEL,
    GUI_BT_STATE_NEARBY,
    GUI_BT_STATE_PAIRED,
    GUI_BT_STOP_LABEL,
    GUI_BT_UNNAMED_ROW,
    GUI_SIM_BADGE,
    GUI_SIM_DEVICES_ENV,
)
from agent_project.gui.activity_bar import ActivityBar
from agent_project.gui.background import run_in_background
from agent_project.gui.bluetooth_rows import (
    DeviceEntry,
    DeviceRow,
    Drawer,
    GroupCard,
    device_secondary,
    icon_name,
    signal_bars,
)
from agent_project.gui.icons import set_button_icon
from agent_project.gui.popups import GlassMenu
from agent_project.gui.theme import TOKENS

PERCENT = 100
_UNNAMED_ICON = "bluetooth"


def signal_percent(rssi: int | None) -> int:
    """RSSI mapped onto a 0-100 scale."""
    if rssi is None:
        return 0
    clamped = max(RSSI_FLOOR, min(RSSI_CEILING, rssi))
    return round((clamped - RSSI_FLOOR) * PERCENT / (RSSI_CEILING - RSSI_FLOOR))


def services_text(services: list[Service]) -> str:
    """Services and characteristics with read / notify / write flags."""
    if not services:
        return GUI_BT_NOT_CONNECTED_DETAILS
    lines: list[str] = []
    for service in services:
        lines.append(service.name or service.uuid)
        lines.extend(
            f"  {item.name or item.uuid}  [{', '.join(item.properties)}]"
            for item in service.characteristics
        )
    return "\n".join(lines)


class _Backdrop(QWidget):
    """The list's background: a click on empty space closes the open drawer."""

    clicked = Signal()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        self.clicked.emit()
        super().mousePressEvent(event)


class BluetoothPanel(QWidget):
    """All radio work happens in background jobs; the window never waits."""

    message = Signal(str)

    def __init__(
        self,
        service_provider: Callable[[], BluetoothService],
        simulated: Callable[[], bool],
        set_simulated: Callable[[bool], None],
    ) -> None:
        super().__init__()
        self._service_provider = service_provider
        self._set_simulated = set_simulated
        self._busy = False
        self._scanning = False
        self._open: DeviceEntry | None = None
        self._hint = ""
        self.entries: list[DeviceEntry] = []
        self.groups: list[GroupCard] = []
        self.connect_buttons: dict[str, QPushButton] = {}
        margin = TOKENS.spacing.md
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(TOKENS.spacing.sm)
        top = QHBoxLayout()
        self.scan_button = QPushButton(GUI_BT_SCAN_LABEL)
        self.scan_button.clicked.connect(self.scan)
        top.addWidget(self.scan_button)
        top.addStretch(1)
        self.more_button = QPushButton()
        self.more_button.setObjectName("round-button")
        set_button_icon(self.more_button, "more")
        self.simulated_action = QAction(GUI_BT_SIMULATED_LABEL, self)
        self.simulated_action.setCheckable(True)
        self.simulated_action.setChecked(simulated())
        self.simulated_action.toggled.connect(self._toggle_simulated)
        self.more_button.clicked.connect(self._show_menu)
        self.more_button.setVisible(bool(os.environ.get(GUI_SIM_DEVICES_ENV)))
        top.addWidget(self.more_button)
        outer.addLayout(top)
        self.spinner = ActivityBar()
        outer.addWidget(self.spinner)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        self.hint.hide()
        outer.addWidget(self.hint)
        self._backdrop = _Backdrop()
        self._backdrop.clicked.connect(self.close_drawer)
        self._rows = QVBoxLayout(self._backdrop)
        self._rows.setContentsMargins(0, 0, 0, margin)
        self._rows.setSpacing(TOKENS.spacing.lg)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self._backdrop)
        outer.addWidget(scroll, 1)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self.refresh()

    def _show_menu(self) -> None:
        if not os.environ.get(GUI_SIM_DEVICES_ENV):
            return
        menu = GlassMenu(self)
        menu.addAction(self.simulated_action)
        menu.exec(self.more_button.mapToGlobal(self.more_button.rect().bottomLeft()))

    # ---- background work --------------------------------------------------

    def _run(
        self, work: Callable[[], Any], after: Callable[[Any], None] | None = None
    ) -> None:
        """Run `work`, then re-read the merged view, all off the UI thread."""
        service = self._service_provider()

        def job() -> tuple[Any, BtView]:
            return work(), service.view()

        def done(result, error: str) -> None:
            self._busy = False
            self._scanning = False
            self.spinner.stop()
            self.scan_button.setText(GUI_BT_SCAN_LABEL)
            if error:
                self.message.emit(GUI_BT_ERROR.format(message=error))
                self.refresh()
                return
            if after is not None:
                after(result[0])
            self._render(result[1])

        self._busy = True
        self.spinner.start()
        run_in_background(job, done)

    def refresh(self) -> None:
        """Re-read the system's view of the devices."""
        if self._busy:
            return
        self._run(lambda: None)

    def scan(self) -> None:
        """Listen for SCAN_DEFAULT_S seconds; the same button stops it."""
        service = self._service_provider()
        if self._scanning:
            service.stop_scan()
            return
        if self._busy:
            return
        self._scanning = True
        self.scan_button.setText(GUI_BT_STOP_LABEL)

        def after(result) -> None:
            self._hint = result[1] or ""

        self._run(lambda: service.scan(SCAN_DEFAULT_S), after)

    def _toggle_simulated(self, checked: bool) -> None:
        self._set_simulated(checked)
        self._hint = ""
        self.refresh()

    # ---- device actions ---------------------------------------------------

    def connect_device(self, device: BtDevice) -> None:
        """Connect an LE device; classic ones are handled in System Settings."""
        if not device.le_id:
            self._open_system_settings()
            return
        service = self._service_provider()
        self._run(
            lambda: service.connect(device.le_id),
            lambda _tree: self.message.emit(GUI_BT_CONNECTED.format(name=device.name)),
        )

    def disconnect_device(self, device: BtDevice) -> None:
        if not device.le_id:
            self._open_system_settings()
            return
        service = self._service_provider()
        self._run(lambda: service.disconnect(device.le_id))

    def forget_device(self, device: BtDevice) -> None:
        """Drop an LE device from our registry; classic pairing is the system's."""
        if not device.le_id or not device.remembered:
            self._open_system_settings()
            return
        service = self._service_provider()
        self._run(lambda: service.forget(device.le_id))

    def _open_system_settings(self) -> None:
        QDesktopServices.openUrl(QUrl(GUI_BT_SETTINGS_URL))
        self.message.emit(GUI_BT_SETTINGS_NOTE)

    # ---- drawers ----------------------------------------------------------

    def close_drawer(self) -> bool:
        """Collapse the open drawer; True when there was one."""
        entry, self._open = self._open, None
        if entry is None or not entry.drawer.is_open():
            return False
        entry.drawer.close_drawer()
        return True

    def _opened(self, entry: DeviceEntry) -> None:
        if self._open is not None and self._open is not entry:
            self._open.drawer.close_drawer()
        self._open = entry

    # ---- drawing ----------------------------------------------------------

    def _clear(self) -> None:
        while self._rows.count():
            widget = self._rows.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self.entries, self.groups = [], []
        self._open = None
        self.connect_buttons = {}

    def _render(self, view: BtView) -> None:
        self._clear()
        self.hint.setText(self._hint)
        self.hint.setVisible(bool(self._hint))
        if view.connected:
            self._add_group(
                GUI_BT_CONNECTED_GROUP,
                [self._device_entry(d, GUI_BT_CONNECTED_GROUP) for d in view.connected],
            )
        self._add_group(
            GUI_BT_KNOWN_GROUP,
            [self._device_entry(d, GUI_BT_KNOWN_GROUP) for d in view.known],
        )
        nearby = [self._device_entry(d, GUI_BT_NEARBY_GROUP) for d in view.nearby]
        if view.unnamed:
            nearby.append(self._unnamed_entry(view.unnamed))
        self._add_group(GUI_BT_NEARBY_GROUP, nearby)
        note = QLabel(PAIR_NOTE)
        note.setObjectName("hint")
        note.setWordWrap(True)
        self._rows.addWidget(note)
        self._rows.addStretch(1)

    def _add_group(self, title: str, entries: list[DeviceEntry]) -> None:
        if not entries:
            empty = QLabel(GUI_BT_NONE)
            empty.setObjectName("hint")
            self._rows.addWidget(self._titled(title, empty))
            return
        group = GroupCard(title, entries)
        self.groups.append(group)
        self.entries.extend(entries)
        for entry in entries:
            entry.toggled.connect(self._opened)
        self._rows.addWidget(group)

    @staticmethod
    def _titled(title: str, body: QWidget) -> QWidget:
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        heading = QLabel(title)
        heading.setObjectName("section-title")
        layout.addWidget(heading)
        layout.addWidget(body)
        return holder

    def _device_entry(self, device: BtDevice, section: str) -> DeviceEntry:
        state = {
            GUI_BT_CONNECTED_GROUP: GUI_BT_CONNECTED_STATE,
            GUI_BT_KNOWN_GROUP: GUI_BT_STATE_PAIRED,
            GUI_BT_NEARBY_GROUP: GUI_BT_STATE_NEARBY,
        }[section]
        if device.app_link:
            state = f"{state} \u00b7 {GUI_BT_LINKED}"
        name = device.name + (f"  [{GUI_SIM_BADGE}]" if device.simulated else "")
        heard = section == GUI_BT_NEARBY_GROUP and device.rssi is not None
        row = DeviceRow(
            name,
            device_secondary(device, state),
            icon_name(device.minor_type),
            signal_bars(signal_percent(device.rssi)) if heard else None,
            connected=section == GUI_BT_CONNECTED_GROUP,
        )
        drawer = Drawer()
        self._fill_drawer(drawer, device, section)
        drawer.finish_actions()
        entry = DeviceEntry(row, drawer, key=device.le_id or device.name)
        if "connect" in drawer.buttons:
            self.connect_buttons[entry.key] = drawer.buttons["connect"]
        return entry

    def _fill_drawer(self, drawer: Drawer, device: BtDevice, section: str) -> None:
        if section == GUI_BT_CONNECTED_GROUP:
            drawer.add_action("disconnect", GUI_BT_DISCONNECT_LABEL).clicked.connect(
                lambda: self.disconnect_device(device)
            )
            drawer.add_action("details", GUI_BT_DETAILS_LABEL).clicked.connect(
                lambda: drawer.show_note(self._details(device))
            )
            return
        drawer.add_action("connect", GUI_BT_CONNECT_LABEL).clicked.connect(
            lambda: self.connect_device(device)
        )
        if section == GUI_BT_KNOWN_GROUP:
            drawer.add_action("forget", GUI_BT_FORGET_LABEL).clicked.connect(
                lambda: self.forget_device(device)
            )

    def _details(self, device: BtDevice) -> str:
        lines = [GUI_BT_DETAIL_KINDS.format(kinds=", ".join(sorted(device.kinds)))]
        if device.rssi is not None:
            lines.append(GUI_BT_DETAIL_SIGNAL.format(rssi=device.rssi))
        if device.battery is not None:
            lines.append(GUI_BT_DETAIL_BATTERY.format(percent=device.battery))
        if device.le_id:
            tree = self._service_provider().services(device.le_id)
            lines.append(services_text(tree))
        return "\n".join(lines)

    def _unnamed_entry(self, devices: tuple[BtDevice, ...]) -> DeviceEntry:
        row = DeviceRow(
            GUI_BT_UNNAMED_ROW.format(count=len(devices)), "", _UNNAMED_ICON, None
        )
        row.detail_label.hide()
        drawer = Drawer()
        drawer.show_note(
            "\n".join(
                GUI_BT_DETAIL_SIGNAL.format(rssi=d.rssi)
                if d.rssi is not None
                else GUI_BT_DETAIL_KINDS.format(kinds=d.name or "?")
                for d in devices
            )
        )
        return DeviceEntry(row, drawer, key="unnamed")
