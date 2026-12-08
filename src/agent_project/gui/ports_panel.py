"""The Ports side panel: USB devices, displays and external volumes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    GUI_PORTS_DETAILS_LABEL,
    GUI_PORTS_DISPLAY_GROUP,
    GUI_PORTS_EJECT_BODY,
    GUI_PORTS_EJECT_LABEL,
    GUI_PORTS_EJECT_TITLE,
    GUI_PORTS_EJECTED,
    GUI_PORTS_ERROR,
    GUI_PORTS_LINK_DOWN,
    GUI_PORTS_LINK_UP,
    GUI_PORTS_MAIN,
    GUI_PORTS_MIRRORED,
    GUI_PORTS_NETWORK_GROUP,
    GUI_PORTS_NONE,
    GUI_PORTS_NOT_MOUNTED,
    GUI_PORTS_PHONE_GROUP,
    GUI_PORTS_REFRESH_LABEL,
    GUI_PORTS_USB_GROUP,
    GUI_PORTS_VOLUME_GROUP,
    GUI_SIM_BADGE,
)
from agent_project.gui.activity_bar import ActivityBar
from agent_project.gui.background import run_in_background
from agent_project.gui.flow_layout import FlowLayout
from agent_project.gui.theme import TOKENS
from agent_project.ports.backends.base import PortsBackend
from agent_project.ports.constants import (
    COMMAND_TIMEOUT_S,
    KIND_NETWORK,
    KIND_PHONE,
    KIND_STORAGE,
    REFRESH_INTERVAL_MS,
)
from agent_project.ports.models import (
    Display,
    NetworkInterface,
    PortsSnapshot,
    UsbDevice,
    Volume,
)

PORTS_TIMEOUT_S = COMMAND_TIMEOUT_S * 4
PortItem = UsbDevice | Display | Volume | NetworkInterface


def _describe(item: PortItem) -> str:
    data = asdict(item) if not isinstance(item, Volume) else item.public()
    return "\n".join(f"{key}: {value}" for key, value in data.items() if value != "")


def _headline(item: PortItem) -> str:
    if isinstance(item, NetworkInterface):
        link = GUI_PORTS_LINK_UP if item.active else GUI_PORTS_LINK_DOWN
        return " \u00b7 ".join(
            x for x in (item.port, item.name, item.ipv4 or link) if x
        )
    if isinstance(item, UsbDevice):
        return " \u00b7 ".join(x for x in (item.name, item.speed) if x)
    if isinstance(item, Display):
        flags = [GUI_PORTS_MAIN] * item.main + [GUI_PORTS_MIRRORED] * item.mirrored
        return " \u00b7 ".join(
            x for x in (item.name, item.resolution, item.refresh, *flags) if x
        )
    state = "" if item.mounted else GUI_PORTS_NOT_MOUNTED
    return " \u00b7 ".join(x for x in (item.name, f"{item.size_gb} GB", state) if x)


def _groups(snapshot: PortsSnapshot) -> list[tuple[str, list[PortItem]]]:
    """Rows grouped for the panel: adapters, phones, storage, other USB, displays."""
    kinds = {KIND_NETWORK: [], KIND_PHONE: [], KIND_STORAGE: []}
    other: list[PortItem] = []
    for device in snapshot.usb:
        kinds.get(device.kind, other).append(device)
    linked = {item.usb_id for item in snapshot.network if item.usb_id}
    adapters = [d for d in kinds[KIND_NETWORK] if d.id not in linked]
    adapters += [item for item in snapshot.network if item.active or item.usb_id]
    return [
        (GUI_PORTS_NETWORK_GROUP, adapters),
        (GUI_PORTS_PHONE_GROUP, kinds[KIND_PHONE]),
        (GUI_PORTS_VOLUME_GROUP, [*kinds[KIND_STORAGE], *snapshot.volumes]),
        (GUI_PORTS_USB_GROUP, other),
        (GUI_PORTS_DISPLAY_GROUP, list(snapshot.displays)),
    ]


class PortsPanel(QWidget):
    """Reads the backend in the background; refreshes every five seconds while shown."""

    message = Signal(str)

    def __init__(self, backend_provider: Callable[[], PortsBackend]) -> None:
        super().__init__()
        self._backend_provider = backend_provider
        self._busy = False
        margin = TOKENS.spacing.md
        outer = QVBoxLayout(self)
        outer.setContentsMargins(margin, margin, margin, margin)
        outer.setSpacing(TOKENS.spacing.sm)
        top = QHBoxLayout()
        self.refresh_button = QPushButton(GUI_PORTS_REFRESH_LABEL)
        self.refresh_button.clicked.connect(lambda: self.refresh(force=True))
        top.addWidget(self.refresh_button)
        top.addStretch(1)
        outer.addLayout(top)
        self.spinner = ActivityBar()
        outer.addWidget(self.spinner)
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
        self.eject_buttons: dict[str, QPushButton] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(REFRESH_INTERVAL_MS)
        self._timer.timeout.connect(self.refresh)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self.refresh()
        self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._timer.stop()
        super().hideEvent(event)

    def refresh(self, force: bool = False) -> None:
        """Read the backend off the UI thread, then redraw."""
        if self._busy:
            return
        self._busy = True
        self.spinner.start()
        backend = self._backend_provider()

        def done(snapshot: PortsSnapshot | None, error: str) -> None:
            self._busy = False
            self.spinner.stop()
            if error:
                self.message.emit(GUI_PORTS_ERROR.format(message=error))
                return
            self._draw(snapshot)

        run_in_background(lambda: backend.snapshot(force=force), done, PORTS_TIMEOUT_S)

    def _clear(self) -> None:
        while self._rows.count():
            widget = self._rows.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self.eject_buttons = {}

    def _draw(self, snapshot: PortsSnapshot) -> None:
        self._clear()
        groups = _groups(snapshot)
        for title, items in groups:
            heading = QLabel(title)
            heading.setObjectName("greeting-sub")
            self._rows.addWidget(heading)
            if not items:
                none = QLabel(GUI_PORTS_NONE)
                none.setObjectName("hint")
                self._rows.addWidget(none)
            for item in items:
                self._rows.addWidget(self._row(item, snapshot.simulated))
        for note in snapshot.notes:
            label = QLabel(note)
            label.setObjectName("hint")
            label.setWordWrap(True)
            self._rows.addWidget(label)
        self._rows.addStretch(1)

    def _row(self, item: PortItem, simulated: bool) -> QWidget:
        card = QFrame()
        card.setObjectName("why-card")
        layout = QVBoxLayout(card)
        badge = f"  [{GUI_SIM_BADGE}]" if simulated else ""
        title = QLabel(_headline(item) + badge)
        title.setWordWrap(True)
        layout.addWidget(title)
        details = QLabel(_describe(item))
        details.setObjectName("hint")
        details.setWordWrap(True)
        details.hide()
        layout.addWidget(details)
        actions = FlowLayout(spacing=TOKENS.spacing.sm)
        toggle = QPushButton(GUI_PORTS_DETAILS_LABEL)
        toggle.clicked.connect(lambda: details.setVisible(not details.isVisible()))
        actions.addWidget(toggle)
        if isinstance(item, Volume) and item.ejectable:
            eject = QPushButton(GUI_PORTS_EJECT_LABEL)
            eject.clicked.connect(lambda _c=False, volume=item: self.eject(volume))
            self.eject_buttons[item.id] = eject
            actions.addWidget(eject)
        layout.addLayout(actions)
        return card

    def eject(self, volume: Volume, *, confirmed: bool = False) -> None:
        """Ask the owner, then eject by id through the backend."""
        if not confirmed and not self._owner_agrees(volume):
            return
        backend = self._backend_provider()

        def done(_result, error: str) -> None:
            self.message.emit(
                GUI_PORTS_ERROR.format(message=error)
                if error
                else GUI_PORTS_EJECTED.format(name=volume.name)
            )
            self.refresh(force=True)

        run_in_background(lambda: backend.eject(volume.bsd_name), done)

    def _owner_agrees(self, volume: Volume) -> bool:
        answer = QMessageBox.question(
            self,
            GUI_PORTS_EJECT_TITLE.format(name=volume.name),
            GUI_PORTS_EJECT_BODY.format(name=volume.name),
        )
        return answer == QMessageBox.StandardButton.Yes
