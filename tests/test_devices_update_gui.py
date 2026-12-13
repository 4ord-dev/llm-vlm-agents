"""Devices panel: offer, grant and run a companion update."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QLabel

from agent_project import keychain
from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.companion_update import MANUAL_UPDATE, bundled_version
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.gui.devices_panel import DevicesPanel

PHONE = "dev-1"
STATE_FILES = (
    "agentic_companion.py",
    "companion.toml",
    "pairs.json",
    "ports-cache.json",
)


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    monkeypatch.setattr(keychain, "_backend", lambda: None)


def _settle() -> None:
    QThreadPool.globalInstance().waitForDone()
    QApplication.processEvents()


def _state(tmp_path: Path) -> Path:
    folder = tmp_path / "state"
    folder.mkdir()
    for name in STATE_FILES:
        (folder / name).write_text("old\n", encoding="utf-8")
    return folder


def _panel(tmp_path: Path, **backend_fields):
    backend = MockBackend()
    for name, value in backend_fields.items():
        setattr(backend, name, value)
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    hub.discover(1)
    hub.pair(PHONE, MOCK_CODE)
    hub.connect(PHONE)
    panel = DevicesPanel(lambda: hub)
    panel.refresh()
    return hub, backend, panel


def _texts(panel: DevicesPanel) -> str:
    return "\n".join(label.text() for label in panel.findChildren(QLabel))


def test_outdated_companion_shows_the_update_button(qapp, tmp_path: Path) -> None:
    hub, backend, panel = _panel(tmp_path)
    try:
        button = panel.row_buttons[PHONE]["update"]
        assert not button.isHidden()
        assert button.isEnabled()
        assert f"bundled {bundled_version()}" in _texts(panel)
        before = len(backend.delivered)
        panel.update_companion(hub.device(PHONE))
        assert panel._grant_card is not None
        assert len(backend.delivered) == before
    finally:
        panel.deleteLater()
        hub.close()


def test_a_successful_update_shows_the_new_version(qapp, tmp_path: Path) -> None:
    state = _state(tmp_path)
    hub, backend, panel = _panel(tmp_path, update_dir=state)
    try:
        panel.update_companion(hub.device(PHONE))
        panel._grant_card.allow()
        _settle()
        assert hub.device(PHONE).companion_version == bundled_version()
        assert "Companion updated to" in _texts(panel)
        assert f"Companion {bundled_version()}, bundled" in _texts(panel)
        assert "update" not in panel.row_buttons[PHONE]
    finally:
        panel.deleteLater()
        hub.close()


def test_a_failed_update_shows_the_rollback(qapp, tmp_path: Path) -> None:
    state = _state(tmp_path)
    hub, backend, panel = _panel(tmp_path, update_dir=state, restart_fails=True)
    try:
        panel.update_companion(hub.device(PHONE))
        panel._grant_card.allow()
        _settle()
        assert "restored" in _texts(panel)
        assert hub.device(PHONE).companion_version == "2"
    finally:
        panel.deleteLater()
        hub.close()


def test_a_blocked_grant_sends_nothing(qapp, tmp_path: Path) -> None:
    hub, backend, panel = _panel(tmp_path)
    try:
        before = len(backend.delivered)
        panel.update_companion(hub.device(PHONE))
        panel._grant_card.block()
        _settle()
        assert len(backend.delivered) == before
    finally:
        panel.deleteLater()
        hub.close()


def test_an_old_companion_gets_the_manual_hint(qapp, tmp_path: Path) -> None:
    hub, backend, panel = _panel(tmp_path, hide_update=True)
    try:
        button = panel.row_buttons[PHONE]["update"]
        assert not button.isEnabled()
        assert button.toolTip() == MANUAL_UPDATE
        assert MANUAL_UPDATE in _texts(panel)
        before = len(backend.delivered)
        button.click()
        panel.update_companion(hub.device(PHONE))
        _settle()
        assert panel._grant_card is None
        assert len(backend.delivered) == before
    finally:
        panel.deleteLater()
        hub.close()
