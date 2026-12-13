"""Devices panel, Settings tab and the window's wiring."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QInputDialog, QLabel, QLineEdit

from agent_project import keychain
from agent_project.consts import (
    COMPANION_LAUNCH_COMMAND,
    COMPANION_LAUNCH_COMMAND_WINDOWS,
    COMPANION_OS_LINUX,
    COMPANION_OS_MACOS,
    COMPANION_OS_WINDOWS,
    COMPANION_SERIAL_HELP,
)
from agent_project.devices.backends.base import BackendError
from agent_project.devices.backends.mock import (
    MANUAL_NAME,
    PHONE_NAME,
    UNREACHABLE_HOST,
    MockBackend,
)
from agent_project.devices.constants import LEVEL_FULL, MOCK_CODE
from agent_project.devices.factory import install_hub
from agent_project.devices.hub import DeviceHub
from agent_project.gui import devices_panel
from agent_project.gui.companion_help import (
    SYSTEMS,
    commands_for,
    service_commands_for,
    tui_command_for,
)
from agent_project.gui.devices_panel import DevicesPanel
from agent_project.gui.devices_settings import DevicesSettingsPage
from agent_project.settings import AppSettings


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    monkeypatch.setattr(keychain, "_backend", lambda: None)


@pytest.fixture
def hub(tmp_path: Path):
    backend = MockBackend()
    made = DeviceHub(backend, tmp_path / "devices.json")
    made.backend = backend
    yield made
    made.close()


def _answer(monkeypatch, text: str) -> None:
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a: (text, True)))


def _settle() -> None:
    QThreadPool.globalInstance().waitForDone()
    QApplication.processEvents()


def test_unavailable_hub_shows_a_notice_and_disables_discover(qapp) -> None:
    panel = DevicesPanel(lambda: None)
    panel.refresh()
    assert not panel._notice.isHidden()
    assert not panel.discover_button.isEnabled()


def test_empty_state_has_steps_with_a_copy_button_per_command(qapp, hub) -> None:
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    assert not panel._empty.isHidden()
    assert list(panel.help.copy_buttons) == list(SYSTEMS)
    install, run = commands_for(COMPANION_OS_LINUX)
    panel.help.copy_buttons[COMPANION_OS_LINUX][1].click()
    assert QApplication.clipboard().text() == run == COMPANION_LAUNCH_COMMAND
    panel.help.copy_buttons[COMPANION_OS_LINUX][0].click()
    assert QApplication.clipboard().text() == install


def test_commands_differ_per_system_and_never_use_uv_run_python(qapp) -> None:
    windows = commands_for(COMPANION_OS_WINDOWS)
    unix = commands_for(COMPANION_OS_MACOS)
    assert windows[1] == COMPANION_LAUNCH_COMMAND_WINDOWS
    assert windows[1].startswith("uv run .\\agentic_companion.py")
    assert unix[1].startswith("uv run companion/agentic_companion.py")
    assert "powershell" in windows[0] and "powershell" not in unix[0]
    for system in SYSTEMS:
        launch = commands_for(system)[1]
        assert "uv run python" not in launch
        assert "--simulate" not in launch


def test_help_has_install_service_and_show_code_per_system(qapp) -> None:
    assert "install-service" in service_commands_for(COMPANION_OS_MACOS)[0]
    assert "install-service" in service_commands_for(COMPANION_OS_LINUX)[0]
    windows = service_commands_for(COMPANION_OS_WINDOWS)
    assert windows[0].startswith("uv run .\\agentic_companion.py install-service")
    assert windows[1].endswith("show-code")
    panel = DevicesPanel(lambda: None)
    for system in SYSTEMS:
        assert len(panel.help.copy_buttons[system]) == 5
        assert "companion_tui.py" in tui_command_for(system)
    assert tui_command_for(COMPANION_OS_WINDOWS) == "uv run .\\companion_tui.py"
    texts = {item.text() for item in panel.help.findChildren(QLabel)}
    assert any("Scheduled Task" in text for text in texts)
    assert any("LaunchAgent" in text for text in texts)
    assert any("systemd" in text for text in texts)


def test_help_has_the_serial_sentence_on_every_system_page(qapp) -> None:
    panel = DevicesPanel(lambda: None)
    for index, system in enumerate(SYSTEMS):
        page = panel.help.tabs.widget(index)
        labels = [item.text() for item in page.findChildren(QLabel)]
        fields = [item.text() for item in page.findChildren(QLineEdit)]
        assert COMPANION_SERIAL_HELP in labels
        assert any("companion_tui.py" in text for text in fields + labels)
        assert any("install-service" in text for text in fields + labels)
        assert len(panel.help.copy_buttons[system]) == 5
    assert "companion_tui.py" in COMPANION_SERIAL_HELP
    assert "install-service" in COMPANION_SERIAL_HELP


def test_add_by_address_creates_a_device_with_that_address(
    qapp, hub, monkeypatch
) -> None:
    _answer(monkeypatch, "192.168.7.5:7788")
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    panel.add_button.click()
    _settle()
    added = [item for item in hub.list_devices() if item.address == "192.168.7.5:7788"]
    assert len(added) == 1
    assert added[0].name == MANUAL_NAME


def test_add_by_address_rejects_a_malformed_address(hub) -> None:
    with pytest.raises(BackendError):
        hub.add_by_address("not an address")
    with pytest.raises(BackendError):
        hub.add_by_address("host:99999")


def test_unreachable_manual_address_reports_an_error(qapp, hub, monkeypatch) -> None:
    _answer(monkeypatch, f"{UNREACHABLE_HOST}:7788")
    messages: list[str] = []
    panel = DevicesPanel(lambda: hub)
    panel.message.connect(messages.append)
    panel.refresh()
    panel.add_button.click()
    _settle()
    assert messages and "not reachable" in messages[0]


def test_nothing_found_on_macos_shows_the_local_network_hint(
    qapp, tmp_path, monkeypatch
) -> None:
    backend = MockBackend(offline=frozenset({"mock-phone", "mock-lamp", "mock-kiosk"}))
    quiet = DeviceHub(backend, tmp_path / "quiet.json")
    monkeypatch.setattr(devices_panel.sys, "platform", "darwin")
    panel = DevicesPanel(lambda: quiet)
    panel.refresh()
    panel.discover_button.click()
    _settle()
    assert not panel.nothing_hint.isHidden()
    assert "Local Network" in panel.nothing_hint.text()
    quiet.close()


def test_nothing_found_elsewhere_shows_no_macos_hint(
    qapp, tmp_path, monkeypatch
) -> None:
    backend = MockBackend(offline=frozenset({"mock-phone", "mock-lamp", "mock-kiosk"}))
    quiet = DeviceHub(backend, tmp_path / "quiet.json")
    monkeypatch.setattr(devices_panel.sys, "platform", "linux")
    panel = DevicesPanel(lambda: quiet)
    panel.refresh()
    panel.discover_button.click()
    _settle()
    assert panel.nothing_hint.isHidden()
    quiet.close()


def test_discover_pair_ping_and_send_from_the_panel(qapp, hub, monkeypatch) -> None:
    messages: list[str] = []
    panel = DevicesPanel(lambda: hub)
    panel.message.connect(messages.append)
    panel.refresh()
    panel.discover_button.click()
    _settle()
    assert panel._empty.isHidden()
    assert sorted(panel.row_buttons) == ["dev-1", "dev-2", "dev-3"]
    assert list(panel.row_buttons["dev-1"]) == ["pair"]

    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a: ("000000", True))
    )
    panel.row_buttons["dev-1"]["pair"].click()
    _settle()
    assert messages and "not accepted" in messages[-1]
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a: (MOCK_CODE, True))
    )
    panel.row_buttons["dev-1"]["pair"].click()
    _settle()
    assert list(panel.row_buttons["dev-1"]) == [
        "ping",
        "message",
        "disconnect",
        "update",
    ]

    panel.row_buttons["dev-1"]["ping"].click()
    _settle()
    _answer(monkeypatch, "Demo starts now")
    panel.row_buttons["dev-1"]["message"].click()
    _settle()
    assert hub.backend.delivered[-1] == (
        PHONE_NAME,
        "notify",
        {"title": "Agentic", "text": "Demo starts now"},
    )
    assert "notify" in panel.log.toPlainText()
    panel.row_buttons["dev-1"]["disconnect"].click()
    _settle()
    assert not hub.device("dev-1").online


def test_offline_paired_device_offers_connect_and_connect_calls_the_hub(
    qapp, hub, monkeypatch
) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    hub.disconnect("dev-1")
    calls: list[str] = []
    real = hub.connect
    monkeypatch.setattr(hub, "connect", lambda i: calls.append(i) or real(i))
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    assert list(panel.row_buttons["dev-1"]) == ["ping", "message", "connect"]
    panel.row_buttons["dev-1"]["connect"].click()
    _settle()
    assert calls == ["dev-1"]
    assert hub.device("dev-1").online
    assert list(panel.row_buttons["dev-1"]) == [
        "ping",
        "message",
        "disconnect",
        "update",
    ]


def test_details_show_tools_mode_paths_and_local_tools(qapp, hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    hub.connect("dev-1")
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    assert "dev-2" not in panel.detail_buttons
    panel.detail_buttons["dev-1"].click()
    _settle()
    text = "\n".join(panel.detail_lines(hub.device("dev-1")))
    assert "list_dir" in text
    assert "Files: Home folder" in text
    assert "/device/dev-1/home" in text
    assert "(read-only)" not in text
    assert "say-hello: Print a greeting." in text
    labels = {item.text() for item in panel.findChildren(QLabel)}
    assert "  /device/dev-1/home" in labels
    panel.detail_buttons["dev-1"].click()
    assert panel.detail_buttons["dev-1"].text() == "Details"
    assert "dev-1" not in panel._open


def test_details_show_virtual_mode_and_read_only_marks(qapp, hub) -> None:
    hub.backend.include_virtual = True
    hub.discover(1)
    hub.pair("dev-4", MOCK_CODE)
    hub.connect("dev-4")
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    panel.detail_buttons["dev-4"].click()
    _settle()
    text = "\n".join(panel.detail_lines(hub.device("dev-4")))
    assert "Files: Virtual paths" in text
    assert "/device/dev-4/test" in text
    assert "/device/dev-4/docs (read-only)" in text


def test_details_mode_texts_and_empty_states(qapp, hub) -> None:
    hub.discover(1)
    hub.pair("dev-2", MOCK_CODE)
    panel = DevicesPanel(lambda: hub)
    lamp = hub.device("dev-2")
    lamp.path_mode = "none"
    lines = panel.detail_lines(lamp)
    assert "Files: No file access" in lines
    assert "Paths: none." in lines
    assert "Local tools: none." in lines
    lamp.path_mode = ""
    assert "Files: not known yet" in panel.detail_lines(lamp)


def test_details_show_serial_ports_with_command_tooltips(qapp, hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    hub.connect("dev-1")
    hub.device("dev-1").ports = [
        {
            "port": "COM3",
            "board_guess": "Arduino",
            "name": "desk-clock",
            "commands": ["get_time", {"name": "set_time", "description": "Set it."}],
        }
    ]
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    panel.detail_buttons["dev-1"].click()
    _settle()
    labels = {item.text(): item for item in panel.findChildren(QLabel)}
    assert "COM3 \u00b7 Arduino \u00b7 desk-clock" in labels
    assert labels["  get_time"].toolTip() == ""
    assert labels["  set_time"].toolTip() == "Set it."
    hub.device("dev-1").ports = []
    panel.refresh()
    texts = [item.text() for item in panel.findChildren(QLabel)]
    assert "COM3 \u00b7 Arduino \u00b7 desk-clock" not in texts
    assert "No serial ports allowed on this device." in texts


def test_connected_mock_phone_shows_its_desk_clock(qapp, hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    hub.connect("dev-1")
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    panel.detail_buttons["dev-1"].click()
    _settle()
    texts = [item.text() for item in panel.findChildren(QLabel)]
    assert any("COM3" in t and "Arduino" in t and "desk-clock" in t for t in texts)
    assert "  get_time" in texts


def test_details_without_ports_say_so(qapp, hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    hub.device("dev-1").ports = []
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    panel.detail_buttons["dev-1"].click()
    texts = [item.text() for item in panel.findChildren(QLabel)]
    assert texts.count("No serial ports allowed on this device.") == 1


def test_rows_show_the_sim_badge_and_status(qapp, hub) -> None:
    hub.discover(1)
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    labels = {item.text() for item in panel.findChildren(QLabel)}
    assert f"{PHONE_NAME}  [SIM]" in labels
    assert "online" in labels


def test_settings_page_round_trips_level_and_features(qapp, hub) -> None:
    hub.discover(1)
    settings = _base_settings()
    page = DevicesSettingsPage(settings, hub.list_devices())
    page.feature_boxes["feature_devices"].setChecked(True)
    page.permission.setCurrentIndex(page.permission.findData(LEVEL_FULL))
    page.read_into(settings)
    assert settings.feature_devices and settings.device_permission == LEVEL_FULL


def test_trust_and_forget_apply_only_when_saved(qapp, hub) -> None:
    hub.discover(1)
    page = DevicesSettingsPage(_base_settings(), hub.list_devices())
    page.trusted_boxes["dev-1"].setChecked(True)
    page.forget_buttons["dev-2"].click()
    assert not hub.device("dev-1").trusted
    assert any(item.id == "dev-2" for item in hub.list_devices())
    page.apply_to(hub)
    assert hub.device("dev-1").trusted
    assert all(item.id != "dev-2" for item in hub.list_devices())


def _base_settings() -> AppSettings:
    from agent_project.settings import load_settings

    return load_settings()


def test_window_exposes_the_hub_context_only_when_the_feature_is_on(
    make_window, hub
) -> None:
    install_hub(hub)
    try:
        window = make_window()
        assert window._chat._device_context() is None
        window._chat.set_settings(
            replace(
                window._chat.settings, feature_devices=True, device_permission="full"
            )
        )
        context = window._chat._device_context()
        assert context.hub is hub and context.level == "full"
    finally:
        install_hub(None)
