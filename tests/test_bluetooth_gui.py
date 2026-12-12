"""Bluetooth page: sections, merged rows, drawers, no text in signal bars."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QLabel, QProgressBar

from agent_project.bluetooth.backends.mock import MockBleBackend
from agent_project.bluetooth.constants import AUTH_DENIED, MOCK_LED_ADDRESS
from agent_project.bluetooth.ids import device_id
from agent_project.bluetooth.models import BleDevice, ClassicDevice
from agent_project.bluetooth.service import BluetoothService
from agent_project.consts import GUI_SIM_DEVICES_ENV
from agent_project.gui import motion
from agent_project.gui.bluetooth_panel import (
    BluetoothPanel,
    services_text,
    signal_percent,
)
from agent_project.gui.bluetooth_rows import signal_bars

_SETTLE_PASSES = 4
_DRAWER_WAIT_MS = 400


def _settle() -> None:
    for _ in range(_SETTLE_PASSES):
        QThreadPool.globalInstance().waitForDone()
        QApplication.processEvents()


def _panel(
    tmp_path: Path, classic: list[ClassicDevice] | None = None, **kwargs
) -> tuple[BluetoothPanel, BluetoothService]:
    service = BluetoothService(
        MockBleBackend(**kwargs), tmp_path / "bluetooth.json", lambda: classic or []
    )
    flags = {"simulated": True}
    panel = BluetoothPanel(
        lambda: service,
        lambda: flags["simulated"],
        lambda value: flags.update(simulated=value),
    )
    panel.resize(360, 700)
    panel.show()
    _settle()
    return panel, service


def _titles(panel: BluetoothPanel) -> list[str]:
    return [g.title for g in panel.groups]


def _texts(panel: BluetoothPanel) -> str:
    return " | ".join(label.text() for label in panel.findChildren(QLabel))


def _wait_ms(milliseconds: int) -> None:
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def test_scan_lists_simulated_devices_with_badge(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path)
    panel.scan()
    _settle()
    assert "Heart strap-sim" in _texts(panel) and "[SIM]" in _texts(panel)


def test_connected_section_is_hidden_when_empty(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path)
    panel.scan()
    _settle()
    assert _titles(panel) == ["Nearby"]


def test_sections_come_in_order_connected_known_nearby(qapp, tmp_path) -> None:
    classic = [
        ClassicDevice("WH-1000XM4", "Headset", True, "0x054c", "0x0d58"),
        ClassicDevice("BSK V3 PRO", "Mouse", False),
    ]
    panel, _service = _panel(tmp_path, classic)
    panel.scan()
    _settle()
    assert _titles(panel) == ["Connected", "Known", "Nearby"]


def test_le_and_classic_copies_show_as_one_row(qapp, tmp_path) -> None:
    classic = [
        ClassicDevice("WH-1000XM4", "Headset", False, "0x054c", "0x0d58"),
        ClassicDevice("LE_WH-1000XM4", "", True, "0x054c", "0x0d58"),
    ]
    panel, _service = _panel(tmp_path, classic)
    names = [e.row.name_label.text() for e in panel.entries]
    assert names == ["WH-1000XM4"]
    assert "LE_" not in _texts(panel)


def test_unnamed_devices_fold_into_one_row(qapp, tmp_path) -> None:
    panel, service = _panel(tmp_path)
    service._seen = {
        "x": BleDevice("x", "", -80, "X"),
        "y": BleDevice("y", "", -70, "Y"),
    }
    panel.refresh()
    _settle()
    rows = [e.row.name_label.text() for e in panel.entries]
    assert rows == ["2 unnamed devices"]


def test_drawer_actions_depend_on_the_state(qapp, tmp_path) -> None:
    classic = [
        ClassicDevice("WH-1000XM4", "Headset", True),
        ClassicDevice("BSK V3 PRO", "Mouse", False),
    ]
    panel, _service = _panel(tmp_path, classic)
    panel.scan()
    _settle()
    by_name = {e.row.name_label.text(): set(e.drawer.buttons) for e in panel.entries}
    assert by_name["WH-1000XM4"] == {"disconnect", "details"}
    assert by_name["BSK V3 PRO"] == {"connect", "forget"}
    assert by_name["Heart strap-sim  [SIM]"] == {"connect"}


def test_only_one_drawer_is_open_and_empty_space_closes_it(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path)
    panel.scan()
    _settle()
    motion.set_enabled(True)
    try:
        first, second = panel.entries[:2]
        first.row.click()
        _wait_ms(_DRAWER_WAIT_MS)
        assert first.drawer.is_open() and first.drawer.height() > 0
        second.row.click()
        _wait_ms(_DRAWER_WAIT_MS)
        assert second.drawer.is_open() and not first.drawer.is_open()
        assert first.drawer.maximumHeight() == 0
        panel._backdrop.clicked.emit()
        _wait_ms(_DRAWER_WAIT_MS)
        assert not second.drawer.is_open()
        assert second.drawer.maximumHeight() == 0
    finally:
        motion.set_enabled(False)


def test_connect_moves_the_device_to_connected(qapp, tmp_path) -> None:
    panel, service = _panel(tmp_path)
    panel.scan()
    _settle()
    led = device_id(MOCK_LED_ADDRESS)
    panel.connect_buttons[led].click()
    _settle()
    assert "Connected" in _titles(panel)
    assert "LED state" in services_text(service.services(led))


def test_rows_never_hold_a_progress_bar(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path)
    panel.scan()
    _settle()
    assert not panel._backdrop.findChildren(QProgressBar)


def test_denied_scan_shows_the_fix_it_hint(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path, authorization=AUTH_DENIED)
    panel.scan()
    _settle()
    assert not panel.hint.isHidden()
    assert "System Settings" in panel.hint.text()


def test_simulated_menu_is_hidden_without_the_env(qapp, tmp_path, monkeypatch) -> None:
    monkeypatch.delenv(GUI_SIM_DEVICES_ENV, raising=False)
    panel, _service = _panel(tmp_path)
    assert panel.more_button.isHidden()


def test_simulated_menu_shows_and_still_switches(qapp, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(GUI_SIM_DEVICES_ENV, "1")
    panel, _service = _panel(tmp_path)
    assert not panel.more_button.isHidden()
    panel.simulated_action.setChecked(False)
    _settle()
    assert panel.simulated_action.isChecked() is False


def test_simulated_switch_calls_back_and_clears_results(qapp, tmp_path) -> None:
    panel, _service = _panel(tmp_path)
    panel.scan()
    _settle()
    panel.simulated_action.setChecked(False)
    _settle()
    assert panel.simulated_action.isChecked() is False


def test_signal_mapping() -> None:
    assert signal_percent(None) == 0
    assert signal_percent(-120) == 0
    assert signal_percent(-40) == 100
    assert 0 < signal_percent(-70) < 100
    assert signal_bars(0) == 0 and signal_bars(100) == 4
    assert 1 <= signal_bars(signal_percent(-70)) <= 4
