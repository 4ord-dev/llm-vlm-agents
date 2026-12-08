"""The Bluetooth side panel: nearby, known, classic, services, simulated switch."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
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
from agent_project.bluetooth.models import BleDevice, ClassicDevice, Service
from agent_project.bluetooth.service import BluetoothService
from agent_project.consts import (
    GUI_BT_CLASSIC_GROUP,
    GUI_BT_CONNECT_LABEL,
    GUI_BT_CONNECTED,
    GUI_BT_CONNECTED_STATE,
    GUI_BT_DETAILS_LABEL,
    GUI_BT_DISCONNECT_LABEL,
    GUI_BT_ERROR,
    GUI_BT_KNOWN_GROUP,
    GUI_BT_NEARBY_GROUP,
    GUI_BT_NONE,
    GUI_BT_NOT_CONNECTED_DETAILS,
    GUI_BT_RSSI,
    GUI_BT_SCAN_LABEL,
    GUI_BT_SCANNING_LABEL,
    GUI_BT_SIMULATED_LABEL,
    GUI_BT_UNKNOWN_RSSI,
    GUI_SIM_BADGE,
)
from agent_project.gui.background import run_in_background
from agent_project.gui.theme import TOKENS

PERCENT = 100


def signal_percent(rssi: int | None) -> int:
    """RSSI mapped onto a 0-100 bar."""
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
        self._nearby: list[BleDevice] = []
        self._hint = ""
        self._classic_list: list[ClassicDevice] = []
        margin = TOKENS.spacing.md
        outer = QVBoxLayout(self)
        outer.setContentsMargins(margin, margin, margin, margin)
        outer.setSpacing(TOKENS.spacing.sm)
        top = QHBoxLayout()
        self.scan_button = QPushButton(GUI_BT_SCAN_LABEL)
        self.scan_button.clicked.connect(self.scan)
        top.addWidget(self.scan_button)
        self.simulated_box = QCheckBox(GUI_BT_SIMULATED_LABEL)
        self.simulated_box.setChecked(simulated())
        self.simulated_box.toggled.connect(self._toggle_simulated)
        top.addWidget(self.simulated_box)
        top.addStretch(1)
        outer.addLayout(top)
        self.spinner = QProgressBar()
        self.spinner.setRange(0, 0)
        self.spinner.hide()
        outer.addWidget(self.spinner)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        self.hint.hide()
        outer.addWidget(self.hint)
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
        self.connect_buttons: dict[str, QPushButton] = {}

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._draw()

    # ---- background work --------------------------------------------------

    def _job(self, work, after: Callable[[object], None] | None = None) -> None:
        def done(result, error: str) -> None:
            self._busy = False
            self.spinner.hide()
            self.scan_button.setText(GUI_BT_SCAN_LABEL)
            self.scan_button.setEnabled(True)
            if error:
                self.message.emit(GUI_BT_ERROR.format(message=error))
            elif after is not None:
                after(result)
            self._draw()

        self._busy = True
        self.spinner.show()
        self.scan_button.setEnabled(False)
        run_in_background(work, done)

    def scan(self) -> None:
        """Listen for SCAN_DEFAULT_S seconds."""
        if self._busy:
            return
        service = self._service_provider()
        self.scan_button.setText(GUI_BT_SCANNING_LABEL)

        def work():
            found, hint = service.scan(SCAN_DEFAULT_S)
            return found, hint, service.classic()

        def after(result) -> None:
            self._nearby, self._hint, self._classic_list = (
                result[0],
                result[1] or "",
                result[2],
            )

        self._job(work, after)

    def _toggle_simulated(self, checked: bool) -> None:
        self._set_simulated(checked)
        self._nearby, self._hint = [], ""
        self._draw()

    def connect_device(self, device: BleDevice) -> None:
        """Connect and remember; the panel is the owner's own click."""
        service = self._service_provider()
        self._job(
            lambda: service.connect(device.id),
            lambda _tree: self.message.emit(GUI_BT_CONNECTED.format(name=device.name)),
        )

    def disconnect_device(self, device: BleDevice) -> None:
        service = self._service_provider()
        self._job(lambda: service.disconnect(device.id))

    # ---- drawing ----------------------------------------------------------

    def _clear(self) -> None:
        while self._rows.count():
            widget = self._rows.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self.connect_buttons = {}

    def _group(self, title: str, rows: list[QWidget]) -> None:
        heading = QLabel(title)
        heading.setObjectName("greeting-sub")
        self._rows.addWidget(heading)
        if not rows:
            none = QLabel(GUI_BT_NONE)
            none.setObjectName("hint")
            self._rows.addWidget(none)
        for row in rows:
            self._rows.addWidget(row)

    def _draw(self) -> None:
        service = self._service_provider()
        self._clear()
        self.hint.setText(self._hint)
        self.hint.setVisible(bool(self._hint))
        live = {d.id for d in service.known() if d.connected}
        nearby = [replace(d, connected=d.id in live) for d in self._nearby]
        self._group(GUI_BT_NEARBY_GROUP, [self._row(d, service) for d in nearby])
        known = [d for d in service.known() if d.id not in {n.id for n in nearby}]
        self._group(GUI_BT_KNOWN_GROUP, [self._row(d, service) for d in known])
        self._group(
            GUI_BT_CLASSIC_GROUP, [self._classic(d) for d in self._classic_list]
        )
        note = QLabel(PAIR_NOTE)
        note.setObjectName("hint")
        note.setWordWrap(True)
        self._rows.addWidget(note)
        self._rows.addStretch(1)

    def _row(self, device: BleDevice, service: BluetoothService) -> QWidget:
        card = QFrame()
        card.setObjectName("why-card")
        layout = QVBoxLayout(card)
        badge = f"  [{GUI_SIM_BADGE}]" if device.simulated else ""
        state = f"  \u00b7 {GUI_BT_CONNECTED_STATE}" if device.connected else ""
        title = QLabel(device.name + badge + state)
        title.setWordWrap(True)
        layout.addWidget(title)
        bar = QProgressBar()
        bar.setRange(0, PERCENT)
        bar.setValue(signal_percent(device.rssi))
        bar.setFormat(
            GUI_BT_RSSI.format(rssi=device.rssi)
            if device.rssi is not None
            else GUI_BT_UNKNOWN_RSSI
        )
        layout.addWidget(bar)
        details = QLabel(services_text(service.services(device.id)))
        details.setObjectName("hint")
        details.setWordWrap(True)
        details.hide()
        layout.addWidget(details)
        actions = QHBoxLayout()
        label = GUI_BT_DISCONNECT_LABEL if device.connected else GUI_BT_CONNECT_LABEL
        handler = self.disconnect_device if device.connected else self.connect_device
        button = QPushButton(label)
        button.clicked.connect(lambda _c=False: handler(device))
        self.connect_buttons[device.id] = button
        actions.addWidget(button)
        toggle = QPushButton(GUI_BT_DETAILS_LABEL)
        toggle.clicked.connect(lambda: details.setVisible(not details.isVisible()))
        actions.addWidget(toggle)
        actions.addStretch(1)
        layout.addLayout(actions)
        return card

    @staticmethod
    def _classic(device: ClassicDevice) -> QWidget:
        kind = f" \u00b7 {device.kind}" if device.kind else ""
        state = f" \u00b7 {GUI_BT_CONNECTED_STATE}" if device.connected else ""
        label = QLabel(device.name + kind + state)
        label.setWordWrap(True)
        return label
