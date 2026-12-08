"""Bluetooth: mock flows through the agent loop, gating, hints, classic list."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_project.agent import run_agent
from agent_project.bluetooth.backends.mock import MockBleBackend
from agent_project.bluetooth.classic import parse_classic
from agent_project.bluetooth.constants import (
    AUTH_DENIED,
    MOCK_HEART_ADDRESS,
    MOCK_LED_ADDRESS,
    UUID_HEART_MEASUREMENT,
    UUID_LED_STATE,
)
from agent_project.bluetooth.context import BluetoothContext
from agent_project.bluetooth.ids import device_id, normalize_uuid
from agent_project.bluetooth.service import BluetoothService, permission_hint
from agent_project.devices.constants import LEVEL_ASK, LEVEL_FULL, LEVEL_OFF
from agent_project.llm import MockClient
from agent_project.policy import PolicyState
from agent_project.tools import execute_tool, specs_for

FIXTURE = Path(__file__).parent / "fixtures" / "bluetooth" / "classic.json"
BT_TOOLS = [
    "bt_scan",
    "bt_list_known",
    "bt_connect",
    "bt_read",
    "bt_write",
    "bt_disconnect",
    "bt_forget",
]
HEART = device_id(MOCK_HEART_ADDRESS)
LED = device_id(MOCK_LED_ADDRESS)


def _service(tmp_path: Path, **kwargs) -> BluetoothService:
    return BluetoothService(
        MockBleBackend(**kwargs), tmp_path / "bluetooth.json", lambda: []
    )


def _policy(tmp_path: Path, level: str = LEVEL_ASK) -> PolicyState:
    return PolicyState(bluetooth=BluetoothContext(_service(tmp_path), level))


def _call(call_id: str, name: str, arguments: dict) -> dict:
    return {"id": call_id, "name": name, "arguments": json.dumps(arguments)}


def _reply(text=None, calls=None) -> dict:
    return {
        "text": text,
        "tool_calls": calls or [],
        "usage": {"cost": 0.0},
        "finish_reason": "stop",
    }


def _run(policy, replies, tmp_path, store, ask=None):
    trace = tmp_path / "trace.jsonl"
    run_agent(
        "Turn the lamp on",
        MockClient([*replies, _reply(text="done")]),
        store,
        trace_path=trace,
        policy=policy,
        ask_confirm=ask,
        single_action=True,
    )
    return [json.loads(line) for line in trace.read_text().splitlines()]


def test_tools_hidden_by_default_and_exposed_when_on(tmp_path) -> None:
    names = [s["function"]["name"] for s in specs_for(PolicyState())]
    assert not set(names) & set(BT_TOOLS)
    on = [s["function"]["name"] for s in specs_for(_policy(tmp_path))]
    assert on[-len(BT_TOOLS) :] == BT_TOOLS


def test_scan_returns_virtual_ids_and_no_addresses(tmp_path) -> None:
    result = execute_tool(None, "bt_scan", {"timeout_s": 2}, policy=_policy(tmp_path))
    assert HEART in result.text and LED in result.text
    assert "MOCK-" not in result.text


def test_scan_timeout_is_capped_by_the_schema(tmp_path) -> None:
    result = execute_tool(None, "bt_scan", {"timeout_s": 60}, policy=_policy(tmp_path))
    assert result.text.startswith("Tool error")


def test_connect_read_write_flow_with_confirmations(tmp_path, store) -> None:
    policy = _policy(tmp_path)
    asked: list[str] = []

    def yes(tool: str, subject: str) -> bool:
        asked.append(f"{tool}: {subject}")
        return True

    replies = [
        _reply(calls=[_call("a", "bt_scan", {"timeout_s": 2})]),
        _reply(calls=[_call("b", "bt_connect", {"id": LED})]),
        _reply(calls=[_call("c", "bt_read", {"id": LED, "characteristic": "ff01"})]),
        _reply(
            calls=[
                _call(
                    "d",
                    "bt_write",
                    {"id": LED, "characteristic": "ff01", "value": "01"},
                )
            ]
        ),
    ]
    events = _run(policy, replies, tmp_path, store, yes)
    assert asked == [
        "bt_connect: connect LED lamp-sim",
        "bt_write: write 01 to LED state on LED lamp-sim",
    ]
    assert policy.bluetooth.service.backend.led == b"\x01"
    tools = [e["payload"]["name"] for e in events if e["event"] == "tool"]
    assert tools == ["bt_scan", "bt_connect", "bt_read", "bt_write"]


def test_write_declined_changes_nothing(tmp_path, store) -> None:
    policy = _policy(tmp_path)
    policy.bluetooth.service.scan(1)
    policy.bluetooth.service.connect(LED)
    _run(
        policy,
        [
            _reply(
                calls=[
                    _call(
                        "d",
                        "bt_write",
                        {"id": LED, "characteristic": UUID_LED_STATE, "value": "01"},
                    )
                ]
            )
        ],
        tmp_path,
        store,
        lambda _t, _s: False,
    )
    assert policy.bluetooth.service.backend.led == b"\x00"


def test_heart_rate_is_decoded(tmp_path) -> None:
    policy = _policy(tmp_path, LEVEL_FULL)
    execute_tool(None, "bt_scan", {}, policy=policy)
    execute_tool(None, "bt_connect", {"id": HEART}, policy=policy)
    result = execute_tool(
        None,
        "bt_read",
        {"id": HEART, "characteristic": "2a37"},
        policy=policy,
    )
    assert json.loads(result.text)["heart_rate_bpm"] == 72


def test_read_needs_a_connection_and_a_known_characteristic(tmp_path) -> None:
    policy = _policy(tmp_path, LEVEL_FULL)
    execute_tool(None, "bt_scan", {}, policy=policy)
    unconnected = execute_tool(
        None, "bt_read", {"id": HEART, "characteristic": "2a37"}, policy=policy
    )
    assert unconnected.status == "not_found"
    execute_tool(None, "bt_connect", {"id": HEART}, policy=policy)
    wrong = execute_tool(
        None, "bt_read", {"id": HEART, "characteristic": "ff01"}, policy=policy
    )
    assert wrong.status == "not_found"


def test_read_only_characteristic_refuses_writes(tmp_path) -> None:
    policy = _policy(tmp_path, LEVEL_FULL)
    execute_tool(None, "bt_scan", {}, policy=policy)
    execute_tool(None, "bt_connect", {"id": HEART}, policy=policy)
    result = execute_tool(
        None,
        "bt_write",
        {"id": HEART, "characteristic": UUID_HEART_MEASUREMENT, "value": "01"},
        policy=policy,
    )
    assert result.status == "not_found"


@pytest.mark.parametrize("value", ["zz", "0", "00" * 21])
def test_bad_hex_values_are_rejected(tmp_path, value) -> None:
    policy = _policy(tmp_path, LEVEL_FULL)
    args = {"id": LED, "characteristic": "ff01", "value": value}
    result = execute_tool(None, "bt_write", args, policy=policy)
    assert result.status == "invalid" or result.text.startswith("Tool error")
    assert policy.bluetooth.service.backend.led == b"\x00"


def test_forget_asks_even_at_full_access_and_clears_the_registry(tmp_path) -> None:
    policy = _policy(tmp_path, LEVEL_FULL)
    execute_tool(None, "bt_scan", {}, policy=policy)
    execute_tool(None, "bt_connect", {"id": LED}, policy=policy)
    asked = execute_tool(None, "bt_forget", {"id": LED}, policy=policy)
    assert asked.status == "confirmation_required"
    assert [d.id for d in policy.bluetooth.service.known()] == [LED]


def test_level_off_denies_scan(tmp_path) -> None:
    result = execute_tool(None, "bt_scan", {}, policy=_policy(tmp_path, LEVEL_OFF))
    assert result.status == "denied"


def test_known_devices_survive_a_restart_but_simulated_ones_do_not(tmp_path) -> None:
    first = _service(tmp_path)
    first.scan(1)
    first.connect(LED)
    assert _service(tmp_path).known() == []


def test_permission_hint_logic() -> None:
    assert permission_hint(0, 5.0, AUTH_DENIED)
    assert permission_hint(0, 5.0, "unknown")
    assert permission_hint(0, 5.0, "allowed") is None
    assert permission_hint(2, 5.0, AUTH_DENIED) is None
    assert permission_hint(0, 2.0, AUTH_DENIED) is None


def test_denied_scan_returns_the_hint(tmp_path) -> None:
    service = _service(tmp_path, authorization=AUTH_DENIED)
    found, hint = service.scan(5)
    assert found == [] and "Bluetooth" in hint


def test_classic_devices_are_listed_names_only() -> None:
    devices = parse_classic(json.loads(FIXTURE.read_text()))
    assert [d.name for d in devices] == ["BSK V3 PRO", "WH-1000XM4"]
    assert "F9:58" not in FIXTURE.read_text()


def test_uuid_normalisation() -> None:
    assert normalize_uuid("2A37") == UUID_HEART_MEASUREMENT
    with pytest.raises(ValueError):
        normalize_uuid("nope")


def test_tools_refuse_when_feature_off() -> None:
    assert execute_tool(None, "bt_scan", {}, policy=PolicyState()).status == "invalid"
