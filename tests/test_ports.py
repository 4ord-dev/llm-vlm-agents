"""Ports: fixture parsing, tool gating through the agent loop, eject safety."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_project.agent import run_agent
from agent_project.devices.constants import LEVEL_ASK, LEVEL_FULL, LEVEL_OFF
from agent_project.llm import MockClient
from agent_project.policy import PolicyState
from agent_project.ports.backends.base import PortsError
from agent_project.ports.backends.fallback import FallbackPortsBackend
from agent_project.ports.backends.mac import MacPortsBackend
from agent_project.ports.backends.mock import MockPortsBackend
from agent_project.ports.constants import CONNECTOR_USB_C
from agent_project.ports.context import PortsContext
from agent_project.tools import execute_tool, specs_for

FIXTURES = Path(__file__).parent / "fixtures" / "ports"
PORT_TOOLS = [
    "list_port_devices",
    "describe_port_device",
    "list_displays",
    "list_network_interfaces",
    "eject_volume",
    "open_display_settings",
]
SSD_VOLUME = "vol-disk4s1"


def _backend(name: str) -> MockPortsBackend:
    return MockPortsBackend(FIXTURES / f"{name}.json")


def _policy(name: str, level: str = LEVEL_ASK) -> PolicyState:
    return PolicyState(ports=PortsContext(_backend(name), level))


def _call(call_id: str, name: str, arguments: dict) -> dict:
    return {"id": call_id, "name": name, "arguments": json.dumps(arguments)}


def _reply(text=None, calls=None) -> dict:
    return {
        "text": text,
        "tool_calls": calls or [],
        "usage": {"cost": 0.0},
        "finish_reason": "stop",
    }


def _run(policy, calls, tmp_path, store, ask=None):
    trace = tmp_path / "trace.jsonl"
    run_agent(
        "Eject the SSD",
        MockClient([_reply(calls=calls), _reply(text="done")]),
        store,
        trace_path=trace,
        policy=policy,
        ask_confirm=ask,
        single_action=True,
    )
    return [json.loads(line) for line in trace.read_text().splitlines()]


def test_no_devices_fixture() -> None:
    snapshot = _backend("no_devices").snapshot()
    assert snapshot.usb == () and snapshot.volumes == ()
    assert snapshot.displays[0].main and snapshot.displays[0].connection == "internal"


def test_hub_keyboard_ssd_fixture() -> None:
    snapshot = _backend("hub_keyboard_ssd").snapshot()
    assert [d.name for d in snapshot.usb] == [
        "USB3.0 Hub",
        "Keyboard K380",
        "Portable SSD T7",
    ]
    assert snapshot.usb[2].speed == "USB 3 (10 Gb/s)"
    assert {d.connector for d in snapshot.usb} == {CONNECTOR_USB_C}
    assert [v.name for v in snapshot.volumes] == ["T7 Demo"]


def test_internal_disks_are_not_listed_as_external() -> None:
    volumes = _backend("hub_keyboard_ssd").snapshot().volumes
    assert all(v.id != "vol-disk0s1" for v in volumes)


def test_hdmi_display_fixture() -> None:
    external = _backend("hdmi_display").snapshot().displays[1]
    assert (external.connection, external.resolution, external.refresh) == (
        "hdmi",
        "1920 x 1080",
        "60.00Hz",
    )
    assert not external.main


def test_connector_stays_unknown_without_evidence() -> None:
    from agent_project.ports.parsing import parse_usb

    profile = {"SPUSBDataType": [{"_name": "Mouse", "location_id": "0x1"}]}
    assert parse_usb(profile)[0].connector == "unknown"


def test_ports_tools_hidden_by_default_and_exposed_when_on() -> None:
    names = [s["function"]["name"] for s in specs_for(PolicyState())]
    assert not set(names) & set(PORT_TOOLS)
    on = [s["function"]["name"] for s in specs_for(_policy("no_devices"))]
    assert on[-len(PORT_TOOLS) :] == PORT_TOOLS


def test_results_carry_no_bsd_names_or_serials() -> None:
    result = execute_tool(
        None, "list_port_devices", {}, policy=_policy("hub_keyboard_ssd")
    )
    assert "disk4" not in result.text.replace(SSD_VOLUME, "")
    assert "serial" not in result.text.lower()


def test_eject_requires_confirmation_and_runs_after_yes(tmp_path, store) -> None:
    policy = _policy("hub_keyboard_ssd")
    asked: list[str] = []

    def yes(_tool: str, subject: str) -> bool:
        asked.append(subject)
        return True

    events = _run(
        policy, [_call("a", "eject_volume", {"id": SSD_VOLUME})], tmp_path, store, yes
    )
    assert asked == ["eject T7 Demo"]
    assert policy.ports.backend.ejected == ["disk4s1"]
    assert any(e["event"] == "confirmation" for e in events)


def test_eject_declined_does_nothing(tmp_path, store) -> None:
    policy = _policy("hub_keyboard_ssd")
    _run(
        policy,
        [_call("a", "eject_volume", {"id": SSD_VOLUME})],
        tmp_path,
        store,
        lambda _t, _s: False,
    )
    assert policy.ports.backend.ejected == []


def test_eject_refuses_unknown_ids_and_raw_paths() -> None:
    policy = _policy("hub_keyboard_ssd", LEVEL_FULL)
    for item in ("vol-disk0s1", "/Volumes/T7 Demo", "disk0"):
        result = execute_tool(None, "eject_volume", {"id": item}, policy=policy)
        assert result.status == "not_found"
    assert policy.ports.backend.ejected == []


def test_full_access_ejects_and_traces_auto_policy(tmp_path, store) -> None:
    policy = _policy("hub_keyboard_ssd", LEVEL_FULL)
    events = _run(
        policy, [_call("a", "eject_volume", {"id": SSD_VOLUME})], tmp_path, store
    )
    assert policy.ports.backend.ejected == ["disk4s1"]
    answers = [e["payload"]["answer"] for e in events if e["event"] == "confirmation"]
    assert answers == ["auto (policy: full)"]


def test_level_off_denies_even_reads() -> None:
    result = execute_tool(
        None, "list_displays", {}, policy=_policy("no_devices", LEVEL_OFF)
    )
    assert result.status == "denied"


def test_reads_need_no_question() -> None:
    result = execute_tool(None, "list_displays", {}, policy=_policy("hdmi_display"))
    assert result.status == "ok" and "DELL" in result.text


def test_open_display_settings_asks_first() -> None:
    policy = _policy("no_devices")
    first = execute_tool(None, "open_display_settings", {}, policy=policy)
    assert first.status == "confirmation_required"
    assert policy.ports.backend.settings_opened == 0


def test_tools_refuse_when_feature_off() -> None:
    result = execute_tool(None, "list_displays", {}, policy=PolicyState())
    assert result.status == "invalid"


def test_mac_backend_rejects_bad_identifiers() -> None:
    backend = MacPortsBackend()
    backend.snapshot = lambda force=False: _backend("hub_keyboard_ssd").snapshot()
    for bad in ("disk4s1; rm -rf /", "../disk4", "disk9"):
        with pytest.raises(PortsError):
            backend.eject(bad)


def test_fallback_reports_missing_libraries() -> None:
    snapshot = FallbackPortsBackend().snapshot()
    assert isinstance(snapshot.notes, tuple)
    with pytest.raises(PortsError):
        FallbackPortsBackend().eject("disk1")
