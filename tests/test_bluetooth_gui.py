"""Bluetooth panel: scan, SIM badge, connect, services, simulated switch."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QLabel

from agent_project.bluetooth.backends.mock import MockBleBackend
from agent_project.bluetooth.constants import AUTH_DENIED, MOCK_LED_ADDRESS
from agent_project.bluetooth.ids import device_id
from agent_project.bluetooth.service import BluetoothService
from agent_project.gui.bluetooth_panel import (
    BluetoothPanel,
    services_text,
    signal_percent,
)


def _settle() -> None:
    for _ in range(3):
        QThreadPool.globalInstance().waitForDone()
        QApplication.processEvents()


def _panel(tmp_path: Path, **kwargs) -> tuple[BluetoothPanel, BluetoothService]:
    service = BluetoothService(
        MockBleBackend(**kwargs), tmp_path / "bluetooth.json", lambda: []
    )
    flags = {"simulated": True}
    panel = BluetoothPanel(
        lambda: service,
        lambda: flags["simulated"],
        lambda value: flags.update(simulated=value),
    )
    return panel, service


def _texts(panel: BluetoothPanel) -> str:
    return " | ".join(label.text() for label in panel.findChildren(QLabel))


def test_scan_lists_simulated_devices_with_badge(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path)
    panel.scan()
    _settle()
    texts = _texts(panel)
    assert "Heart strap-sim" in texts and "[SIM]" in texts


def test_connect_shows_services_and_a_disconnect_button(qapp, tmp_path) -> None:
    panel, service = _panel(tmp_path)
    panel.scan()
    _settle()
    led = device_id(MOCK_LED_ADDRESS)
    panel.connect_buttons[led].click()
    _settle()
    assert panel.connect_buttons[led].text() == "Disconnect"
    assert "LED state" in services_text(service.services(led))
    assert "write" in services_text(service.services(led))


def test_denied_scan_shows_the_fix_it_hint(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path, authorization=AUTH_DENIED)
    panel.scan()
    _settle()
    assert not panel.hint.isHidden()
    assert "System Settings" in panel.hint.text()


def test_simulated_switch_calls_back_and_clears_results(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path)
    panel.scan()
    _settle()
    panel.simulated_box.setChecked(False)
    assert "Heart strap-sim" not in _texts(panel)


def test_signal_bar_mapping() -> None:
    assert signal_percent(None) == 0
    assert signal_percent(-120) == 0
    assert signal_percent(-40) == 100
    assert 0 < signal_percent(-70) < 100
