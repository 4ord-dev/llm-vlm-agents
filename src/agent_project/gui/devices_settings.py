"""Settings tab "Devices": feature switches, permission level, trusted devices."""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    GUI_FEATURE_BLUETOOTH_LABEL,
    GUI_FEATURE_DEVICES_LABEL,
    GUI_FEATURE_PORTS_LABEL,
    GUI_FEATURES_HINT,
    GUI_FORGET_LABEL,
    GUI_KNOWN_DEVICES_LABEL,
    GUI_NO_KNOWN_DEVICES,
    GUI_PERMISSION_HINT,
    GUI_PERMISSION_LABEL,
    GUI_PRINT_PERMISSION_HINT,
    GUI_PRINT_PERMISSION_LABEL,
    GUI_SIM_BADGE,
    GUI_TRUSTED_LABEL,
)
from agent_project.devices.constants import LEVEL_LABELS
from agent_project.devices.hub import DeviceHub
from agent_project.devices.models import Device
from agent_project.gui.form_helpers import HintLabel
from agent_project.gui.theme import TOKENS
from agent_project.printing.constants import LEVEL_LABELS as PRINT_LEVEL_LABELS
from agent_project.settings import AppSettings


@dataclass
class DeviceChanges:
    """What the owner changed on known devices; applied when Settings is saved."""

    trusted: dict[str, bool] = field(default_factory=dict)
    forgotten: set[str] = field(default_factory=set)


class DevicesSettingsPage(QWidget):
    """Reads its state from AppSettings and the hub; writes both on request."""

    def __init__(self, settings: AppSettings, devices: list[Device]) -> None:
        super().__init__()
        self._changes = DeviceChanges()
        layout = QVBoxLayout(self)
        layout.setSpacing(TOKENS.spacing.md)
        layout.addWidget(HintLabel(GUI_FEATURES_HINT))
        self.feature_boxes = {
            "feature_devices": QCheckBox(GUI_FEATURE_DEVICES_LABEL),
            "feature_ports": QCheckBox(GUI_FEATURE_PORTS_LABEL),
            "feature_bluetooth": QCheckBox(GUI_FEATURE_BLUETOOTH_LABEL),
        }
        for name, box in self.feature_boxes.items():
            box.setChecked(getattr(settings, name))
            layout.addWidget(box)
        layout.addWidget(QLabel(GUI_PERMISSION_LABEL))
        self.permission = QComboBox()
        for level, label in LEVEL_LABELS.items():
            self.permission.addItem(label, level)
        self.permission.setCurrentIndex(
            max(self.permission.findData(settings.device_permission), 0)
        )
        layout.addWidget(self.permission)
        layout.addWidget(HintLabel(GUI_PERMISSION_HINT))
        layout.addWidget(QLabel(GUI_PRINT_PERMISSION_LABEL))
        self.print_permission = QComboBox()
        for level, label in PRINT_LEVEL_LABELS.items():
            self.print_permission.addItem(label, level)
        self.print_permission.setCurrentIndex(
            max(self.print_permission.findData(settings.print_permission), 0)
        )
        layout.addWidget(self.print_permission)
        layout.addWidget(HintLabel(GUI_PRINT_PERMISSION_HINT))
        layout.addWidget(QLabel(GUI_KNOWN_DEVICES_LABEL))
        self.trusted_boxes: dict[str, QCheckBox] = {}
        self.forget_buttons: dict[str, QPushButton] = {}
        self._rows: dict[str, QWidget] = {}
        for device in devices:
            layout.addWidget(self._row(device))
        if not devices:
            layout.addWidget(HintLabel(GUI_NO_KNOWN_DEVICES))
        layout.addStretch(1)

    def _row(self, device: Device) -> QWidget:
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        badge = f"  [{GUI_SIM_BADGE}]" if device.simulated else ""
        trusted = QCheckBox(GUI_TRUSTED_LABEL)
        trusted.setChecked(device.trusted)
        trusted.toggled.connect(
            lambda on, item=device.id: self._changes.trusted.__setitem__(item, on)
        )
        forget = QPushButton(GUI_FORGET_LABEL)
        forget.clicked.connect(lambda _c=False, item=device.id: self._forget(item))
        box.addWidget(QLabel(device.name + badge), 1)
        box.addWidget(trusted)
        box.addWidget(forget)
        self.trusted_boxes[device.id] = trusted
        self.forget_buttons[device.id] = forget
        self._rows[device.id] = row
        return row

    def _forget(self, device_id: str) -> None:
        self._changes.forgotten.add(device_id)
        self._rows[device_id].setEnabled(False)

    def read_into(self, settings: AppSettings) -> None:
        for name, box in self.feature_boxes.items():
            setattr(settings, name, box.isChecked())
        settings.device_permission = str(self.permission.currentData())
        settings.print_permission = str(self.print_permission.currentData())

    def apply_to(self, hub: DeviceHub) -> None:
        """Write trust changes and forgets to the hub."""
        for device_id in self._changes.forgotten:
            hub.forget(device_id)
        for device_id, trusted in self._changes.trusted.items():
            if device_id not in self._changes.forgotten:
                hub.set_trusted(device_id, trusted)
