"""Devices: the decision table, the hub with the mock backend, the registry."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_project import keychain
from agent_project.devices.backends.base import BackendError
from agent_project.devices.backends.mock import PHONE_NAME, MockBackend
from agent_project.devices.constants import (
    CLASS_ACT,
    CLASS_DISCONNECT,
    CLASS_FORGET,
    CLASS_NOTIFY,
    CLASS_PAIR,
    CLASS_READ,
    LEVEL_ASK,
    LEVEL_FULL,
    LEVEL_OFF,
    LEVEL_TRUSTED,
    MOCK_CODE,
)
from agent_project.devices.hub import DeviceHub
from agent_project.devices.namespace import interpret_device_path, show_path
from agent_project.devices.policy import decide

ALLOW, ASK, DENY = "allow", "ask", "deny"
CLASSES = [
    CLASS_READ,
    CLASS_NOTIFY,
    CLASS_ACT,
    CLASS_DISCONNECT,
    CLASS_PAIR,
    CLASS_FORGET,
]
# (level, trusted) -> verdicts in CLASSES order
TABLE = {
    (LEVEL_OFF, False): [DENY] * 6,
    (LEVEL_OFF, True): [DENY] * 6,
    (LEVEL_ASK, False): [ALLOW, ASK, ASK, ASK, ASK, ASK],
    (LEVEL_ASK, True): [ALLOW, ASK, ASK, ASK, ASK, ASK],
    (LEVEL_TRUSTED, False): [ALLOW, ASK, ASK, ASK, ASK, ASK],
    (LEVEL_TRUSTED, True): [ALLOW, ALLOW, ASK, ASK, ASK, ASK],
    (LEVEL_FULL, False): [ALLOW, ALLOW, ALLOW, ALLOW, ASK, ASK],
    (LEVEL_FULL, True): [ALLOW, ALLOW, ALLOW, ALLOW, ASK, ASK],
}


@pytest.mark.parametrize(("level", "trusted"), sorted(TABLE))
def test_decide_table(level: str, trusted: bool) -> None:
    got = [decide(level, trusted, klass) for klass in CLASSES]
    assert got == TABLE[(level, trusted)]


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


def test_discover_assigns_stable_virtual_ids(hub: DeviceHub) -> None:
    devices = hub.discover(1)
    assert [item.id for item in devices] == ["dev-1", "dev-2", "dev-3"]
    again = hub.discover(1)
    assert [item.id for item in again] == ["dev-1", "dev-2", "dev-3"]
    public = json.dumps([item.public() for item in devices])
    assert "192.168.1.20" not in public
    assert "192.168.x.x" in public


def test_pair_needs_the_right_code_then_send_works(hub: DeviceHub) -> None:
    hub.discover(1)
    with pytest.raises(BackendError):
        hub.pair("dev-1", "000000")
    assert not hub.device("dev-1").paired
    hub.pair("dev-1", MOCK_CODE)
    assert hub.device("dev-1").paired
    hub.send("dev-1", "notify", {"title": "Hi", "text": "Demo starts now"})
    assert hub.backend.delivered == [
        (PHONE_NAME, "notify", {"title": "Hi", "text": "Demo starts now"})
    ]


def test_send_before_pairing_is_refused(hub: DeviceHub) -> None:
    hub.discover(1)
    with pytest.raises(BackendError, match="not paired"):
        hub.send("dev-1", "ping", {})


def test_unknown_device_id(hub: DeviceHub) -> None:
    with pytest.raises(BackendError, match="No device"):
        hub.device("dev-9")


def test_registry_keeps_names_and_trust_but_never_keys(
    hub: DeviceHub, tmp_path: Path
) -> None:
    hub.discover(1)
    hub.pair("dev-1", MOCK_CODE)
    hub.set_trusted("dev-1", True)
    raw = (tmp_path / "devices.json").read_text()
    saved = json.loads(raw)
    assert saved["devices"][0]["trusted"] is True
    assert "key_hex" not in raw and "secret" not in raw
    key = hub._session_keys["mock-phone"].hex()
    assert key not in raw
    reloaded = DeviceHub(MockBackend(), tmp_path / "devices.json")
    assert reloaded.device("dev-1").trusted is True
    assert not reloaded.device("dev-1").paired


def test_forget_removes_device_and_key(hub: DeviceHub) -> None:
    hub.discover(1)
    hub.pair("dev-2", MOCK_CODE)
    hub.forget("dev-2")
    assert "dev-2" not in [item.id for item in hub.list_devices()]
    assert "mock-lamp" not in hub._session_keys


def test_offline_device_cannot_be_reached(tmp_path: Path) -> None:
    made = DeviceHub(MockBackend(offline=frozenset({"mock-lamp"})), tmp_path / "d.json")
    try:
        found = made.discover(1)
        assert [item.id for item in found] == ["dev-1", "dev-2"]
    finally:
        made.close()


def test_namespace_strips_id_or_name_and_reserves_port() -> None:
    home = interpret_device_path("/device/dev-1/home/note.txt", "dev-1", PHONE_NAME)
    assert home.companion == "/home/note.txt"
    named = interpret_device_path(f"/device/{PHONE_NAME}/home", "dev-1", PHONE_NAME)
    assert named.companion == "/home"
    assert show_path("dev-1", "/home") == "/device/dev-1/home"
    reserved = interpret_device_path("/bluetooth/speaker", "dev-1", PHONE_NAME)
    assert reserved.message == "reserved, empty"
    alone = interpret_device_path("/device", "dev-1", PHONE_NAME)
    assert alone.kind == "list"


def test_activity_log_and_listener(hub: DeviceHub) -> None:
    lines: list[str] = []
    hub.add_listener(lines.append)
    hub.discover(1)
    assert any("discover" in line for line in hub.activity())
    assert lines
