"""A changed tools hash reloads the device once. An old companion is left alone."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QLabel

from agent_project.consts import GUI_TOOLS_UPDATED
from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import (
    CMD_PING,
    MOCK_CODE,
    TOOLS_ABSENT,
    TOOLS_SAME,
    TOOLS_UPDATED,
)
from agent_project.devices.hub import DeviceHub
from agent_project.gui.devices_panel import DevicesPanel

PHONE = "dev-1"
PHONE_KEY = "mock-phone"
EXTRA = "lamp_on"


def _fetches(backend: MockBackend) -> int:
    return sum(item[1] == "list_tools" for item in backend.delivered)


def test_a_changed_hash_reloads_tools_once_and_the_same_hash_does_not(
    tmp_path: Path,
) -> None:
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        before = _fetches(backend)
        same = hub.sync_tools(PHONE, hub.send(PHONE, CMD_PING, {}))
        assert same == TOOLS_SAME
        assert _fetches(backend) == before
        backend.extra_tools[PHONE_KEY] = (EXTRA,)
        changed = hub.sync_tools(PHONE, hub.send(PHONE, CMD_PING, {}))
        assert changed == TOOLS_UPDATED
        assert _fetches(backend) == before + 1
        device = hub.device(PHONE)
        assert EXTRA in device.allowed_tools
        assert device.tool_catalog[0]["name"] == "say-hello"
        again = hub.sync_tools(PHONE, hub.send(PHONE, CMD_PING, {}))
        assert again == TOOLS_SAME
        assert _fetches(backend) == before + 1
    finally:
        hub.close()


def test_a_new_port_changes_the_hash(tmp_path: Path) -> None:
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        before = _fetches(backend)
        backend.extra_ports[PHONE_KEY] = ("COM5",)
        assert hub.sync_tools(PHONE, hub.send(PHONE, CMD_PING, {})) == TOOLS_UPDATED
        assert _fetches(backend) == before + 1
    finally:
        hub.close()


def test_an_old_companion_without_a_hash_does_not_crash(tmp_path: Path) -> None:
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        backend.hide_hash = True
        before = _fetches(backend)
        reply = hub.send(PHONE, CMD_PING, {})
        assert "tools_hash" not in reply
        assert hub.sync_tools(PHONE, reply) == TOOLS_ABSENT
        assert _fetches(backend) == before
    finally:
        hub.close()


def test_the_devices_row_says_tools_updated(qapp, tmp_path: Path) -> None:
    del qapp
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    panel = DevicesPanel(lambda: hub)
    try:
        hub.discover(1)
        panel._note_updated([PHONE])
        texts = [label.text() for label in panel.findChildren(QLabel)]
        assert GUI_TOOLS_UPDATED in texts
    finally:
        panel.deleteLater()
        hub.close()
