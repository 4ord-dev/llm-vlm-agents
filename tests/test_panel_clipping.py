"""Side-panel buttons wrap inside their card; nothing is clipped or scrolls."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QFrame, QPushButton, QScrollArea

from agent_project import keychain
from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.devices.models import Device
from agent_project.gui.devices_panel import DevicesPanel
from agent_project.gui.ports_panel import PortsPanel
from agent_project.gui.theme import TOKENS, build_qss
from agent_project.ports.backends.mock import MockPortsBackend

FIXTURE = Path(__file__).parent / "fixtures" / "ports" / "hub_keyboard_ssd.json"
_WIDTHS = (220, 280, 360)
_HEIGHT = 700
_PAIRED_BUTTONS = 3


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    monkeypatch.setattr(keychain, "_backend", lambda: None)


@pytest.fixture(autouse=True)
def styled(qapp):
    qapp.setStyleSheet(build_qss())
    yield
    qapp.setStyleSheet("")


def _settle() -> None:
    QThreadPool.globalInstance().waitForDone()
    for _ in range(4):
        QApplication.processEvents()


def _assert_buttons_inside_cards(panel) -> None:
    cards = [
        card
        for card in panel.findChildren(QFrame)
        if card.objectName() == "why-card" and card.isVisible()
    ]
    assert cards
    for card in cards:
        for button in (b for b in card.findChildren(QPushButton) if b.isVisible()):
            inside = card.rect().contains(button.mapTo(card, button.rect().topLeft()))
            right = button.mapTo(card, button.rect().bottomRight())
            assert inside and card.rect().contains(right), button.text()
            assert button.width() >= button.sizeHint().width(), button.text()


@pytest.mark.parametrize("width", _WIDTHS)
def test_device_card_buttons_fit_the_card(qapp, tmp_path, width) -> None:
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    panel = DevicesPanel(lambda: hub)
    panel.setFixedSize(width, _HEIGHT)
    panel.show()
    panel.discover_button.click()
    _settle()
    paired = hub.list_devices()[0]
    hub.pair(paired.id, MOCK_CODE)
    panel.refresh()
    _settle()
    assert len(panel.row_buttons[paired.id]) == _PAIRED_BUTTONS
    _assert_buttons_inside_cards(panel)
    hub.close()
    panel.close()


@pytest.mark.parametrize("width", _WIDTHS)
def test_ports_card_buttons_fit_the_card(qapp, width) -> None:
    panel = PortsPanel(lambda: MockPortsBackend(FIXTURE))
    panel.setFixedSize(width, _HEIGHT)
    panel.show()
    panel.refresh()
    _settle()
    _assert_buttons_inside_cards(panel)
    panel.close()


@pytest.mark.parametrize("width", _WIDTHS[1:])
def test_companion_steps_fit_the_dock_width(qapp, tmp_path, width) -> None:
    hub = DeviceHub(MockBackend(), tmp_path / "devices.json")
    panel = DevicesPanel(lambda: hub)
    panel.setFixedSize(width, _HEIGHT)
    panel.show()
    panel.refresh()
    _settle()
    assert panel._empty.isVisible()
    _assert_buttons_inside_cards(panel)
    hub.close()
    panel.close()


def test_offline_device_and_help_cards_fit_the_dock(qapp, tmp_path) -> None:
    device = Device(
        id="dev-1",
        key="kitchen",
        name="Kitchen speaker",
        simulated=True,
        online=False,
        last_seen="2026-12-09T14:32:00",
    )

    class _Hub:
        def list_devices(self) -> list[Device]:
            return [device]

        def add_listener(self, _listener) -> None:
            return None

        def activity(self) -> list[str]:
            return []

    del tmp_path
    panel = DevicesPanel(lambda: _Hub())
    panel.setFixedSize(TOKENS.layout.list_panel_width, _HEIGHT)
    panel.show()
    panel.refresh()
    panel._empty.show()
    _settle()
    scroll = panel.findChild(QScrollArea)
    assert scroll is not None
    width = scroll.viewport().width()
    cards = [
        card for card in panel.findChildren(QFrame) if card.objectName() == "why-card"
    ]
    assert len(cards) >= 2
    for card in cards:
        assert card.minimumSizeHint().width() <= width
        assert card.geometry().right() <= width
    panel.close()


def test_the_pulse_overlay_stays_inside_the_composer(make_window) -> None:
    window = make_window()
    window.resize(1180, 800)
    window.show()
    _settle()
    window._composer.send_button.set_busy_state(True)
    _settle()
    panel = window._composer
    try:
        assert panel.rect().contains(panel.pulse.geometry())
    finally:
        panel.pulse.set_running(False)
