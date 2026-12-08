"""Ports panel: groups, simulated badge, eject, timer lifecycle."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QLabel

from agent_project.gui.ports_panel import PortsPanel
from agent_project.ports.backends.mock import MockPortsBackend
from agent_project.ports.constants import REFRESH_INTERVAL_MS

FIXTURE = Path(__file__).parent / "fixtures" / "ports" / "hub_keyboard_ssd.json"


def _settle() -> None:
    QThreadPool.globalInstance().waitForDone()
    QApplication.processEvents()


def _texts(panel: PortsPanel) -> list[str]:
    return [label.text() for label in panel.findChildren(QLabel)]


def test_panel_lists_three_groups_with_sim_badge(qapp) -> None:
    panel = PortsPanel(lambda: MockPortsBackend(FIXTURE))
    panel.refresh()
    _settle()
    texts = " | ".join(_texts(panel))
    for expected in (
        "Network adapters",
        "Phones",
        "Storage",
        "Other USB",
        "Displays",
        "Keyboard K380",
    ):
        assert expected in texts
    assert "[SIM]" in texts
    assert list(panel.eject_buttons) == ["vol-disk4s1"]


def test_eject_removes_the_volume_after_the_owner_agrees(qapp) -> None:
    backend = MockPortsBackend(FIXTURE)
    panel = PortsPanel(lambda: backend)
    panel.refresh()
    _settle()
    volume = backend.snapshot().volumes[0]
    panel.eject(volume, confirmed=True)
    _settle()
    _settle()
    assert backend.ejected == ["disk4s1"]
    assert panel.eject_buttons == {}


def test_declining_the_question_ejects_nothing(qapp, monkeypatch) -> None:
    backend = MockPortsBackend(FIXTURE)
    panel = PortsPanel(lambda: backend)
    monkeypatch.setattr(panel, "_owner_agrees", lambda _volume: False)
    panel.eject(backend.snapshot().volumes[0])
    _settle()
    assert backend.ejected == []


def test_timer_runs_only_while_the_panel_is_shown(qapp) -> None:
    panel = PortsPanel(lambda: MockPortsBackend(FIXTURE))
    assert panel._timer.interval() == REFRESH_INTERVAL_MS
    panel.show()
    assert panel._timer.isActive()
    panel.hide()
    assert not panel._timer.isActive()
    _settle()
