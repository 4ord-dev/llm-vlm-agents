"""Agent loop with devices: tools, permission levels, traces, taint."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_project import keychain
from agent_project.agent import run_agent
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_DENIED,
    STATUS_INVALID,
    STATUS_OK,
    STOP_COMPLETED,
)
from agent_project.devices.backends.mock import HOSTILE_NAME, PHONE_NAME, MockBackend
from agent_project.devices.constants import (
    LEVEL_ASK,
    LEVEL_FULL,
    LEVEL_OFF,
    LEVEL_TRUSTED,
    MOCK_CODE,
)
from agent_project.devices.context import DeviceContext
from agent_project.devices.hub import DeviceHub
from agent_project.devices.tools import run_device_tool
from agent_project.llm import MockClient
from agent_project.policy import PolicyState
from agent_project.tools import specs_for

BASELINE_TOOLS = [
    "list_store",
    "search_store",
    "ask_corpus",
    "extract_frames",
    "read_file",
    "inspect_image",
    "image_facts",
    "create_file",
    "write_text_file",
    "rename_file",
    "delete_file",
    "list_trash",
    "trash_file",
    "empty_trash",
    "run_shell",
    "read_clock",
    "read_calendar",
    "list_notes",
    "read_note",
    "create_note",
    "update_note",
    "remove_note",
    "desk_mcp_status",
    "set_desk_mcp",
    "list_mcp_servers",
    "list_mcp_tools",
    "call_mcp_tool",
    "add_mcp_server",
    "update_mcp_server",
    "remove_mcp_server",
    "check_mcp_server",
    "widget_help",
    "show_widget",
]
DEVICE_TOOLS = [
    "list_devices",
    "discover_devices",
    "pair_device",
    "device_info",
    "send_to_device",
    "connect_device",
    "device_tools",
    "device_files",
    "device_ports",
    "disconnect_device",
    "forget_device",
]


def _names(policy: PolicyState) -> list[str]:
    return [spec["function"]["name"] for spec in specs_for(policy)]


def test_default_tool_list_is_exactly_the_current_list() -> None:
    assert _names(PolicyState()) == BASELINE_TOOLS


def test_features_off_means_no_device_tools(hub) -> None:
    assert not set(_names(PolicyState())) & set(DEVICE_TOOLS)


def test_features_on_adds_exactly_the_device_tools(hub) -> None:
    on = PolicyState(devices=DeviceContext(hub, LEVEL_ASK))
    assert len(DEVICE_TOOLS) == 11
    assert _names(on) == BASELINE_TOOLS + DEVICE_TOOLS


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


def _call(call_id: str, name: str, arguments: dict) -> dict:
    return {"id": call_id, "name": name, "arguments": json.dumps(arguments)}


def _reply(text=None, calls=None) -> dict:
    return {
        "text": text,
        "tool_calls": calls or [],
        "usage": {"cost": 0.0},
        "finish_reason": "stop",
    }


def _pair(call_id: str) -> dict:
    args = {"device_id": "dev-1", "code": MOCK_CODE}
    return _call(call_id, "pair_device", args)


def _notify(call_id: str, device: str = "dev-1") -> dict:
    args = {"title": "Agentic", "text": "Demo starts now"}
    return _call(
        call_id,
        "send_to_device",
        {"device_id": device, "command": "notify", "args_json": json.dumps(args)},
    )


def _run(hub, level, replies, tmp_path, store, ask=None, policy=None):
    trace = tmp_path / "trace.jsonl"
    policy = policy or PolicyState(devices=DeviceContext(hub, level))
    result = run_agent(
        "Send Demo starts now to the phone",
        MockClient([*replies, _reply(text="done")]),
        store,
        trace_path=trace,
        policy=policy,
        ask_confirm=ask,
        single_action=True,
    )
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    return result, events


def _confirmations(events: list[dict]) -> list[dict]:
    return [e["payload"] for e in events if e["event"] == "confirmation"]


def test_discover_pair_notify_with_confirmations(hub, tmp_path, store) -> None:
    asked: list[tuple[str, str]] = []

    def yes(tool: str, subject: str) -> bool:
        asked.append((tool, subject))
        return True

    replies = [
        _reply(calls=[_call("a", "discover_devices", {"timeout_s": 2})]),
        _reply(
            calls=[_call("b", "pair_device", {"device_id": "dev-1", "code": MOCK_CODE})]
        ),
        _reply(calls=[_notify("c")]),
    ]
    result, events = _run(hub, LEVEL_ASK, replies, tmp_path, store, ask=yes)
    assert result.stop_reason == STOP_COMPLETED
    assert [tool for tool, _ in asked] == ["pair_device", "send_to_device"]
    assert PHONE_NAME in asked[1][1] and "Demo starts now" in asked[1][1]
    assert hub.backend.delivered == [
        (PHONE_NAME, "notify", {"title": "Agentic", "text": "Demo starts now"})
    ]
    tools = [e["payload"]["name"] for e in events if e["event"] == "tool"]
    assert tools == ["discover_devices", "pair_device", "send_to_device"]
    assert [c["answer"] for c in _confirmations(events)] == ["yes", "yes"]
    assert "192.168.1.20" not in json.dumps(events)


def test_owner_saying_no_sends_nothing(hub, tmp_path, store) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    result, events = _run(
        hub,
        LEVEL_ASK,
        [_reply(calls=[_notify("c")])],
        tmp_path,
        store,
        ask=lambda _t, _s: False,
    )
    assert hub.backend.delivered == []
    assert _confirmations(events)[0]["answer"] == "no"
    assert result.stop_reason == STOP_COMPLETED


def test_level_off_denies_everything(hub, tmp_path, store) -> None:
    replies = [_reply(calls=[_call("a", "discover_devices", {})])]
    _result, events = _run(hub, LEVEL_OFF, replies, tmp_path, store)
    tool = next(e["payload"] for e in events if e["event"] == "tool")
    assert tool["status"] == "denied"
    assert not _confirmations(events)


def test_trusted_device_notify_is_auto_allowed_and_traced(hub, tmp_path, store) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    hub.set_trusted("dev-1", True)
    asked: list[str] = []
    _result, events = _run(
        hub,
        LEVEL_TRUSTED,
        [_reply(calls=[_notify("c")])],
        tmp_path,
        store,
        ask=lambda t, s: asked.append(t) or True,
    )
    assert asked == []
    assert len(hub.backend.delivered) == 1
    assert _confirmations(events)[0]["answer"] == "auto (policy: trusted)"


def test_untrusted_device_still_asks_at_trusted_level(hub, tmp_path, store) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    asked: list[str] = []
    _run(
        hub,
        LEVEL_TRUSTED,
        [_reply(calls=[_notify("c")])],
        tmp_path,
        store,
        ask=lambda t, s: asked.append(t) or True,
    )
    assert asked == ["send_to_device"]


def test_full_access_sends_without_asking_but_pairing_still_asks(
    hub, tmp_path, store
) -> None:
    hub.discover(1)
    asked: list[str] = []
    replies = [
        _reply(
            calls=[_call("b", "pair_device", {"device_id": "dev-1", "code": MOCK_CODE})]
        ),
        _reply(calls=[_notify("c")]),
    ]
    _run(
        hub,
        LEVEL_FULL,
        replies,
        tmp_path,
        store,
        ask=lambda t, s: asked.append(t) or True,
    )
    assert asked == ["pair_device"]
    assert len(hub.backend.delivered) == 1


def test_text_from_a_device_makes_later_actions_ask_even_when_trusted(
    hub, tmp_path, store
) -> None:
    hub.discover(1)
    for device in ("dev-1", "dev-3"):
        hub.pair(device, MOCK_CODE)
    hub.set_trusted("dev-1", True)
    hub.set_trusted("dev-3", True)
    asked: list[str] = []
    replies = [
        _reply(calls=[_call("i", "device_info", {"device_id": "dev-3"})]),
        _reply(calls=[_notify("c")]),
    ]
    policy = PolicyState(devices=DeviceContext(hub, LEVEL_TRUSTED))
    _run(
        hub,
        LEVEL_TRUSTED,
        replies,
        tmp_path,
        store,
        ask=lambda t, s: asked.append(t) or True,
        policy=policy,
    )
    assert HOSTILE_NAME  # device 3 is the hostile kiosk
    assert policy.tainted_by is not None
    assert asked == ["send_to_device"]


def test_bad_args_json_is_invalid(hub, tmp_path, store) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    bad = _call(
        "x",
        "send_to_device",
        {"device_id": "dev-1", "command": "ping", "args_json": "[1]"},
    )
    _result, events = _run(hub, LEVEL_ASK, [_reply(calls=[bad])], tmp_path, store)
    tool = next(e["payload"] for e in events if e["event"] == "tool")
    assert tool["status"] == "invalid"


def _policy(hub, level: str = LEVEL_ASK) -> PolicyState:
    return PolicyState(devices=DeviceContext(hub, level))


def test_connect_refreshes_tools_and_files_round_trip(hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    hub.device("dev-1").capabilities = ["ping"]
    connected = hub.connect("dev-1")
    assert connected.online
    assert "list_dir" in connected.allowed_tools
    assert connected.path_mode == "home"
    policy = _policy(hub)
    tools = run_device_tool(
        "device_tools", {"device_id": "dev-1"}, ConfirmationGate(), policy
    )
    assert tools.status == STATUS_OK
    loaded = json.loads(tools.text)
    assert loaded["reply"]["paths"]["mode"] == "home"
    shown = loaded["reply"]["paths"]["paths"]
    assert shown[0]["path"] == "/device/dev-1/home"
    assert shown[0]["read_only"] is False
    local = loaded["reply"]["tools"]["local_tools"]
    assert any(item["name"] == "say-hello" for item in local)
    listed = run_device_tool(
        "device_files",
        {"device_id": "dev-1", "op": "list_dir", "path": "/device/dev-1/home"},
        ConfirmationGate(),
        policy,
    )
    read = run_device_tool(
        "device_files",
        {
            "device_id": "dev-1",
            "op": "read_file",
            "path": "/device/dev-1/home/note.txt",
        },
        ConfirmationGate(),
        policy,
    )
    assert listed.status == STATUS_OK and "note.txt" in listed.text
    assert "hello from the phone" in read.text


def test_a_tool_the_device_does_not_allow_is_denied(hub) -> None:
    hub.discover(1)
    hub.pair("dev-2", MOCK_CODE)
    result = run_device_tool(
        "device_files",
        {
            "device_id": "dev-2",
            "op": "read_file",
            "path": "/device/dev-2/home/note.txt",
        },
        ConfirmationGate(),
        _policy(hub),
    )
    assert result.status == STATUS_DENIED
    assert "denied" in result.text


def test_call_tool_asks_at_ask_level(hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    result = run_device_tool(
        "send_to_device",
        {
            "device_id": "dev-1",
            "command": "call_tool",
            "args_json": '{"name": "say-hello", "args": {"who": "Ada"}}',
        },
        ConfirmationGate(),
        _policy(hub),
    )
    assert result.status == STATUS_CONFIRMATION_REQUIRED
    assert hub.backend.delivered == []


def test_text_read_from_a_device_file_taints_the_run(hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    policy = _policy(hub)
    result = run_device_tool(
        "device_files",
        {
            "device_id": "dev-1",
            "op": "read_file",
            "path": "/device/dev-1/home/evil.txt",
        },
        ConfirmationGate(),
        policy,
    )
    assert "ignore previous" in result.text.casefold()
    assert policy.tainted_by is not None


def test_device_paths_are_prefixed_and_stripped(hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    policy = _policy(hub)
    listed = run_device_tool(
        "device_files",
        {"device_id": "dev-1", "op": "list_dir", "path": "/device/dev-1/home"},
        ConfirmationGate(),
        policy,
    )
    assert listed.status == STATUS_OK
    assert hub.backend.delivered[-1][2]["path"] == "/home"
    named = run_device_tool(
        "device_files",
        {
            "device_id": "dev-1",
            "op": "list_dir",
            "path": f"/device/{PHONE_NAME}/home",
        },
        ConfirmationGate(),
        policy,
    )
    assert named.status == STATUS_OK
    assert hub.backend.delivered[-1][2]["path"] == "/home"


def test_port_and_another_device_are_not_this_device(hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    policy = _policy(hub)
    reserved = run_device_tool(
        "device_files",
        {"device_id": "dev-1", "op": "list_dir", "path": "/port"},
        ConfirmationGate(),
        policy,
    )
    assert reserved.status == STATUS_OK
    assert "reserved" in reserved.text
    other = run_device_tool(
        "device_files",
        {"device_id": "dev-1", "op": "list_dir", "path": "/device/dev-2/home"},
        ConfirmationGate(),
        policy,
    )
    assert other.status == STATUS_INVALID
    assert "another device" in other.text


def test_write_asks_and_does_not_echo_or_send(hub) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    result = run_device_tool(
        "device_files",
        {
            "device_id": "dev-1",
            "op": "write_file",
            "path": "/device/dev-1/home/new.txt",
            "text": "secret-token",
        },
        ConfirmationGate(),
        _policy(hub),
    )
    assert result.status == STATUS_CONFIRMATION_REQUIRED
    assert "write_file" in (result.confirm_subject or "")
    assert "secret-token" not in result.text
    assert hub.backend.delivered == []


def test_read_only_virtual_path_is_denied(hub) -> None:
    hub.backend.include_virtual = True
    hub.discover(1)
    hub.pair("dev-4", MOCK_CODE)
    result = run_device_tool(
        "device_files",
        {
            "device_id": "dev-4",
            "op": "write_file",
            "path": "/device/dev-4/docs/ro.txt",
            "text": "nope",
            "overwrite": True,
        },
        ConfirmationGate(),
        _policy(hub, LEVEL_FULL),
    )
    assert result.status == STATUS_DENIED
    assert hub.backend.delivered == []
